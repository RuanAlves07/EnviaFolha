"""Invalidação de envios de holerite registrados por engano.

Um envio válido (status 'sent' ou 'accepted') faz o holerite sumir da tela de
envio e bloqueia um novo envio do mesmo arquivo. Quando um lote saiu errado
(por exemplo, o PDF do 13º processado como Mensal), os registros desse lote são
marcados como 'voided': deixam de contar como entregues, mas continuam no banco
para auditoria. Depois disso o PDF correto pode ser processado e enviado.
"""

import os
import re
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.models.payroll_send import PayrollSend
from app.services.payroll_types import PAYROLL_TYPES, payroll_type_label

DELIVERED_STATUSES = ('accepted', 'sent')
VOIDED_STATUS = 'voided'

# Horário de Brasília (sem horário de verão desde 2019).
BRT = timezone(timedelta(hours=-3))

_FILENAME = re.compile(r'^EN_.+_([0-9]+)_([0-9]{2})_([0-9]{4})\.pdf$', re.IGNORECASE)


def available_delivery_key(db, key: str) -> str:
    """Chave de idempotência livre para um novo registro de envio.

    A chave é derivada de colaborador + competência + arquivo + canal + destino.
    Se já existe um registro com ela (envio invalidado ou que falhou), o novo
    registro recebe um sufixo; senão o INSERT viola a restrição UNIQUE e o envio
    trava.
    """
    exists = db.query(PayrollSend.id).filter(PayrollSend.idempotency_key == key).first()
    return f'{key}:{uuid.uuid4().hex[:12]}' if exists else key


def _parse_day(value: Any, field: str) -> Optional[date]:
    text = str(value or '').strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f'{field} inválida, use AAAA-MM-DD') from exc


def parse_filters(data: Dict[str, Any]) -> Dict[str, Any]:
    payroll_type = str(data.get('payroll_type') or '').strip()
    if payroll_type not in PAYROLL_TYPES:
        raise ValueError('Tipo de holerite inválido')
    try:
        month = int(data.get('month'))
        year = int(data.get('year'))
    except (TypeError, ValueError) as exc:
        raise ValueError('Mês e ano são obrigatórios') from exc
    if not 1 <= month <= 12 or year < 2000:
        raise ValueError('Mês/ano inválidos')

    channel = str(data.get('channel') or '').strip().lower() or None
    if channel and channel not in ('whatsapp', 'email'):
        raise ValueError('Canal inválido')

    sent_from = _parse_day(data.get('sent_from'), 'Data inicial')
    sent_to = _parse_day(data.get('sent_to'), 'Data final')
    if sent_from and sent_to and sent_from > sent_to:
        raise ValueError('A data inicial é posterior à data final')

    return {
        'payroll_type': payroll_type,
        'month': month,
        'year': year,
        'channel': channel,
        'sent_from': sent_from,
        'sent_to': sent_to,
    }


def _local_day(value: Optional[datetime]) -> Optional[date]:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(BRT).date()


def find_deliveries(db, filters: Dict[str, Any]) -> List[PayrollSend]:
    """Envios válidos cujo arquivo é do tipo e competência informados."""
    query = db.query(PayrollSend).filter(PayrollSend.status.in_(DELIVERED_STATUSES))
    if filters['channel']:
        query = query.filter(PayrollSend.channel == filters['channel'])

    matches = []
    for delivery in query.all():
        match = _FILENAME.match(os.path.basename(delivery.file_path or ''))
        if not match:
            continue
        payroll_type, month, year = match.group(1), int(match.group(2)), int(match.group(3))
        if (payroll_type, month, year) != (filters['payroll_type'], filters['month'], filters['year']):
            continue
        day = _local_day(delivery.sent_at)
        if filters['sent_from'] and (day is None or day < filters['sent_from']):
            continue
        if filters['sent_to'] and (day is None or day > filters['sent_to']):
            continue
        matches.append(delivery)
    return matches


def summarize(deliveries: List[PayrollSend], filters: Dict[str, Any]) -> Dict[str, Any]:
    by_day = defaultdict(lambda: defaultdict(int))
    for delivery in deliveries:
        day = _local_day(delivery.sent_at)
        by_day[day.isoformat() if day else 'sem data'][delivery.channel or 'whatsapp'] += 1

    return {
        'payroll_type': filters['payroll_type'],
        'payroll_type_label': payroll_type_label(filters['payroll_type']),
        'month': filters['month'],
        'year': filters['year'],
        'total': len(deliveries),
        'by_day': [
            {'day': day, 'channels': dict(channels), 'count': sum(channels.values())}
            for day, channels in sorted(by_day.items())
        ],
        'sample': sorted({os.path.basename(d.file_path or '') for d in deliveries})[:10],
    }


def void_deliveries(db, filters: Dict[str, Any], reason: str, user) -> Dict[str, Any]:
    reason = str(reason or '').strip()
    if len(reason) < 10:
        raise ValueError('Informe o motivo da invalidação (mínimo de 10 caracteres)')
    if len(reason) > 500:
        raise ValueError('Motivo muito longo (máximo de 500 caracteres)')

    deliveries = find_deliveries(db, filters)
    summary = summarize(deliveries, filters)
    now = datetime.now(timezone.utc).isoformat()
    for delivery in deliveries:
        extra = dict(delivery.extra_data or {})
        extra['voided'] = {
            'previous_status': delivery.status,
            'reason': reason,
            'by_user_id': user.id,
            'by_username': user.username,
            'at': now,
        }
        delivery.extra_data = extra
        delivery.status = VOIDED_STATUS
        # Libera a chave de idempotência para o reenvio do arquivo correto.
        if delivery.idempotency_key and ':voided' not in delivery.idempotency_key:
            delivery.idempotency_key = f'{delivery.idempotency_key}:voided:{delivery.id}'
    db.commit()
    return summary
