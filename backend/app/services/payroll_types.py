"""Tipos de holerite e renderização dos textos de envio.

O tipo é o código que já faz parte do nome do arquivo processado
(EN_MATRICULA_TIPO_MES_ANO.pdf). Arquivos no formato legado
(MATRICULA_holerite_mes_ano.pdf) são sempre holerites mensais.
"""

import os
import re
from typing import Dict, Optional


DEFAULT_PAYROLL_TYPE = '11'

PAYROLL_TYPES: Dict[str, Dict[str, str]] = {
    '11': {
        'dir': 'Mensal',
        'label': 'Mensal',
        'document': 'holerite',
    },
    '31': {
        'dir': 'Adiantamento_13',
        'label': 'Adiantamento 13º',
        'document': 'adiantamento do 13º salário',
    },
    '32': {
        'dir': '13_Integral',
        'label': '13º Integral',
        'document': '13º salário',
    },
    '21': {
        'dir': 'Ferias',
        'label': 'Férias',
        'document': 'recibo de férias',
    },
    '91': {
        'dir': 'Adiantamento_Salarial',
        'label': 'Adiantamento Salarial',
        'document': 'adiantamento salarial',
    },
}

MONTH_NAMES = {
    1: 'janeiro', 2: 'fevereiro', 3: 'março', 4: 'abril',
    5: 'maio', 6: 'junho', 7: 'julho', 8: 'agosto',
    9: 'setembro', 10: 'outubro', 11: 'novembro', 12: 'dezembro',
}

_MONTH_NUMBERS = {name: number for number, name in MONTH_NAMES.items()}
_MONTH_NUMBERS['marco'] = 3

_NEW_FORMAT = re.compile(r'^EN_.+_([0-9]+)_([0-9]{2})_([0-9]{4})\.pdf$', re.IGNORECASE)
_LEGACY_FORMAT = re.compile(r'^.+_holerite_[a-zçã]+_[0-9]{4}\.pdf$', re.IGNORECASE)


def is_valid_payroll_type(payroll_type: Optional[str]) -> bool:
    return str(payroll_type or '') in PAYROLL_TYPES


def payroll_type_label(payroll_type: Optional[str]) -> str:
    info = PAYROLL_TYPES.get(str(payroll_type or ''))
    return info['label'] if info else 'Desconhecido'


def payroll_type_from_filename(filename: str) -> Optional[str]:
    """Retorna o código do tipo a partir do nome do arquivo, ou None."""
    name = os.path.basename(str(filename or ''))
    match = _NEW_FORMAT.match(name)
    if match:
        code = match.group(1)
        return code if code in PAYROLL_TYPES else None
    if _LEGACY_FORMAT.match(name):
        return DEFAULT_PAYROLL_TYPE
    return None


def _parse_month_year(month_year: Optional[str]):
    """Aceita '2026-11', '11/2026', '11_2026' e 'novembro_2026'."""
    value = str(month_year or '').strip().lower()
    match = re.match(r'^(\d{4})-(\d{1,2})$', value)
    if match:
        return int(match.group(2)), int(match.group(1))
    match = re.match(r'^(\d{1,2})[/_](\d{4})$', value)
    if match:
        return int(match.group(1)), int(match.group(2))
    match = re.match(r'^([a-zçã]+)_(\d{4})$', value)
    if match and match.group(1) in _MONTH_NUMBERS:
        return _MONTH_NUMBERS[match.group(1)], int(match.group(2))
    return None, None


def build_replacements(employee_name: Optional[str], month_year: Optional[str], payroll_type: Optional[str]) -> Dict[str, str]:
    """Valores dos placeholders aceitos nos textos de WhatsApp e e-mail."""
    name = (employee_name or '').strip() or 'Colaborador(a)'
    first_name = name.split()[0]
    month, year = _parse_month_year(month_year)
    if month and 1 <= month <= 12:
        competence = f'{MONTH_NAMES[month]} de {year}'
        month_name = MONTH_NAMES[month]
        year_text = str(year)
    else:
        competence = str(month_year or '')
        month_name = ''
        year_text = ''

    info = PAYROLL_TYPES.get(str(payroll_type or '')) or PAYROLL_TYPES[DEFAULT_PAYROLL_TYPE]
    return {
        'nome': name,
        'primeiro_nome': first_name,
        'mes_anterior': competence,
        'competencia': competence,
        'mes': month_name,
        'ano': year_text,
        'tipo': info['document'],
    }


def render_template(template: str, replacements: Dict[str, str]) -> str:
    """Substitui {placeholder} conhecidos e mantém o restante do texto intacto."""
    rendered = str(template or '')
    for key, value in replacements.items():
        rendered = rendered.replace('{' + key + '}', value)
    return rendered
