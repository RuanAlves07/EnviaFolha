"""Conferência da competência e do tipo impressos no PDF de holerites.

O cabeçalho do demonstrativo traz a competência e o tipo de cálculo, por
exemplo: "Demonstrativo de Pagamento de Salário ... 10/2026 Mensal". Antes de
segmentar, comparamos isso com o tipo/mês/ano escolhidos na tela. Assim um PDF
de outubro não é gravado (e enviado) como novembro, nem um 13º como Mensal.
"""

import re
import unicodedata
from collections import Counter
from typing import Dict, List, Optional

import PyPDF2

# mm/aaaa que não seja parte de uma data dd/mm/aaaa (ex.: data de admissão).
_COMPETENCE = re.compile(r'(?<![\d/])(0[1-9]|1[0-2])/(20\d{2})(?![\d/])[ \t]*([^\n]{0,40})')


def _normalize(text: str) -> str:
    text = unicodedata.normalize('NFKD', text or '')
    return ''.join(ch for ch in text if not unicodedata.combining(ch)).lower()


def detect_type(label: str) -> Optional[str]:
    """Tipo de holerite a partir do texto ao lado da competência, ou None."""
    text = _normalize(label)
    if 'ferias' in text:
        return '21'
    if re.search(r'\b13|decimo|decimo terceiro', text):
        if 'adiant' in text or '1a parc' in text or 'primeira' in text:
            return '31'
        return '32'
    if 'adiant' in text:
        return '91'
    if 'mensal' in text:
        return '11'
    return None


def detect_page(text: str) -> Optional[Dict]:
    """Competência do demonstrativo de uma página (primeira ocorrência)."""
    match = _COMPETENCE.search(text or '')
    if not match:
        return None
    label = match.group(3).strip()
    return {
        'month': int(match.group(1)),
        'year': int(match.group(2)),
        'label': label,
        'payroll_type': detect_type(label),
    }


def detect_pdf(pdf_path: str, max_pages: int = 10) -> Optional[Dict]:
    """Competência predominante nas primeiras páginas do PDF, ou None."""
    with open(pdf_path, 'rb') as file_obj:
        reader = PyPDF2.PdfReader(file_obj)
        pages: List[Dict] = []
        for page in reader.pages[:max_pages]:
            detected = detect_page(page.extract_text() or '')
            if detected:
                pages.append(detected)
    if not pages:
        return None
    (month, year, payroll_type), _ = Counter(
        (p['month'], p['year'], p['payroll_type']) for p in pages
    ).most_common(1)[0]
    label = next(p['label'] for p in pages if (p['month'], p['year'], p['payroll_type']) == (month, year, payroll_type))
    return {'month': month, 'year': year, 'payroll_type': payroll_type, 'label': label}


def find_mismatch(detected: Optional[Dict], payroll_type: str, month: int, year: int) -> List[str]:
    """Lista de divergências entre o PDF e o que foi escolhido (vazia se confere)."""
    if not detected:
        return []
    problems = []
    if (detected['month'], detected['year']) != (month, year):
        problems.append('competence')
    if detected['payroll_type'] and detected['payroll_type'] != payroll_type:
        problems.append('type')
    return problems
