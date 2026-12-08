#!/usr/bin/env python3
"""Auditoria: competência/tipo do nome do arquivo x cabeçalho do holerite.

Somente leitura. Percorre as pastas de holerites processados e enviados, abre
cada PDF (senha: 4 primeiros dígitos do CPF), lê a competência e o tipo
impressos no cabeçalho ("10/2026 Mensal") e compara com o que está no nome do
arquivo (EN_MATRICULA_TIPO_MES_ANO.pdf). Cruza com payroll_sends para mostrar o
que já foi enviado com o rótulo errado.

Uso (dentro do container do backend):
    python scripts/maintenance/audit_payroll_competence.py
    python scripts/maintenance/audit_payroll_competence.py --csv /app/auditoria_holerites.csv
    python scripts/maintenance/audit_payroll_competence.py --year 2026
"""

from __future__ import annotations

import argparse
import csv
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import timedelta, timezone

from common import ensure_backend_on_path

ensure_backend_on_path()

import PyPDF2  # noqa: E402

from app.models.base import SessionLocal  # noqa: E402
from app.models.employee import Employee  # noqa: E402
from app.models.payroll_send import PayrollSend  # noqa: E402
from app.services.payroll_competence import detect_page  # noqa: E402
from app.services.payroll_types import payroll_type_label  # noqa: E402

FILENAME = re.compile(r'^EN_(\d+)_(\d+)_(\d{2})_(\d{4})\.pdf$', re.IGNORECASE)
BRT = timezone(timedelta(hours=-3))
DELIVERED = ('sent', 'accepted')


def candidate_dirs(kind: str):
    if kind == 'processed':
        names = [os.getenv('PROCESSED_DIR', ''), 'processed', 'holerites_formatados_final',
                 '/app/processed', '/app/holerites_formatados_final']
    else:
        names = [os.getenv('SENT_DIR', ''), 'sent', 'enviados', '/app/sent', '/app/enviados']
    seen = []
    for name in names:
        if name:
            path = os.path.abspath(name)
            if os.path.isdir(path) and path not in seen:
                seen.append(path)
    return seen


def normalize_uid(value) -> str:
    digits = re.sub(r'\D', '', str(value or ''))
    return digits.lstrip('0') or ('0' if digits else '')


def read_header(path: str, passwords):
    """Retorna (texto da 1ª página, erro)."""
    try:
        reader = PyPDF2.PdfReader(path)
        if reader.is_encrypted:
            opened = False
            for password in passwords:
                try:
                    if reader.decrypt(password):
                        opened = True
                        break
                except Exception:
                    continue
            if not opened:
                return None, 'senha_desconhecida'
        return reader.pages[0].extract_text() or '', None
    except Exception as exc:  # PDF corrompido etc.
        return None, f'erro_leitura: {exc}'


def fmt_local(value):
    if not value:
        return ''
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(BRT).strftime('%d/%m/%Y %H:%M')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--csv', default='/app/auditoria_holerites.csv', help='Arquivo CSV de saída')
    parser.add_argument('--year', type=int, help='Só arquivos deste ano de competência (pelo nome)')
    args = parser.parse_args()

    db = SessionLocal()
    try:
        cpf_by_uid = defaultdict(set)
        for uid, cpf in db.query(Employee.unique_id, Employee.cpf).all():
            digits = re.sub(r'\D', '', str(cpf or ''))
            if uid and len(digits) >= 4:
                cpf_by_uid[normalize_uid(uid)].add(digits[:4])

        sends = defaultdict(list)
        for row in db.query(PayrollSend.file_path, PayrollSend.channel, PayrollSend.status,
                            PayrollSend.sent_at).all():
            sends[os.path.basename(row.file_path or '').lower()].append(row)
    finally:
        db.close()

    rows = []
    for kind in ('processed', 'sent'):
        for base in candidate_dirs(kind):
            for root, _, files in os.walk(base):
                for filename in sorted(files):
                    match = FILENAME.match(filename)
                    if not match:
                        continue
                    uid, ftype, fmonth, fyear = match.group(1), match.group(2), int(match.group(3)), int(match.group(4))
                    if args.year and fyear != args.year:
                        continue
                    path = os.path.join(root, filename)
                    passwords = sorted(cpf_by_uid.get(normalize_uid(uid), set())) + ['0000', '']
                    text, error = read_header(path, passwords)
                    detected = detect_page(text) if text is not None else None

                    if error:
                        status = error
                    elif not detected:
                        status = 'sem_cabecalho'
                    elif (detected['month'], detected['year']) != (fmonth, fyear):
                        status = 'COMPETENCIA_DIFERENTE'
                    elif detected['payroll_type'] and detected['payroll_type'] != ftype:
                        status = 'TIPO_DIFERENTE'
                    else:
                        status = 'ok'

                    delivered = [s for s in sends.get(filename.lower(), []) if s.status in DELIVERED]
                    rows.append({
                        'status': status,
                        'arquivo': filename,
                        'local': kind,
                        'caminho': path,
                        'nome_tipo': payroll_type_label(ftype),
                        'nome_competencia': f'{fmonth:02d}/{fyear}',
                        'pdf_tipo': (payroll_type_label(detected['payroll_type']) if detected and detected['payroll_type']
                                     else (detected['label'] if detected else '')),
                        'pdf_competencia': f"{detected['month']:02d}/{detected['year']}" if detected else '',
                        'envios_validos': len(delivered),
                        'enviado_em': '; '.join(f'{fmt_local(s.sent_at)} {s.channel}' for s in delivered),
                    })

    with open(args.csv, 'w', newline='', encoding='utf-8-sig') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()) if rows else ['status'], delimiter=';')
        writer.writeheader()
        writer.writerows(rows)

    print(f'{len(rows)} holerites conferidos. Relatório: {args.csv}\n')
    print('Resumo por pasta (tipo/competência do nome) e resultado:')
    summary = Counter((r['nome_tipo'], r['nome_competencia'], r['status']) for r in rows)
    for (tipo, comp, status), count in sorted(summary.items(), key=lambda i: (i[0][1][-4:], i[0][1][:2], i[0][0], i[0][2])):
        print(f'  {tipo:<22} {comp}  {status:<24} {count}')

    wrong = [r for r in rows if r['status'] in ('COMPETENCIA_DIFERENTE', 'TIPO_DIFERENTE')]
    print('\nDivergências (nome do arquivo -> conteúdo real):')
    if not wrong:
        print('  nenhuma')
    groups = Counter((r['nome_tipo'], r['nome_competencia'], r['pdf_tipo'], r['pdf_competencia'],
                      r['envios_validos'] > 0) for r in wrong)
    for (ntipo, ncomp, ptipo, pcomp, sent), count in sorted(groups.items()):
        situacao = 'já enviados' if sent else 'não enviados'
        print(f'  {count:>4} arquivos {ntipo} {ncomp} -> PDF diz {ptipo} {pcomp} ({situacao})')

    unreadable = sum(1 for r in rows if r['status'] not in ('ok', 'COMPETENCIA_DIFERENTE', 'TIPO_DIFERENTE'))
    if unreadable:
        print(f'\n{unreadable} arquivo(s) não puderam ser conferidos (veja a coluna status no CSV).')


if __name__ == '__main__':
    main()
