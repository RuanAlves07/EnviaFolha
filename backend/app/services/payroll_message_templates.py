"""Textos de envio de holerites por tipo (WhatsApp e e-mail).

Ficam salvos em system_settings (chave payroll_message_templates) como JSON:
{"11": {"whatsapp": [...], "email_subject": "...", "email_body": "..."}, ...}
Tipos sem texto salvo usam os padrões abaixo.
"""

import copy
from typing import Dict, List, Optional

from app.models.base import SessionLocal
from app.models.system_setting import SystemSetting
from app.services.payroll_types import PAYROLL_TYPES


SETTING_KEY = 'payroll_message_templates'
MAX_WHATSAPP_TEMPLATES = 8
MAX_WHATSAPP_LENGTH = 4000
MAX_SUBJECT_LENGTH = 200
MAX_BODY_LENGTH = 10000

_EMAIL_SIGNATURE = (
    'Em caso de dúvidas, entre em contato com o Departamento de Recursos Humanos.\n\n'
    'Atenciosamente,\nRecursos Humanos'
)

DEFAULT_TEMPLATES: Dict[str, Dict] = {
    '11': {
        'whatsapp': [
            "Olá {nome}, segue seu holerite de {mes_anterior}. A senha para abrir o arquivo são os 4 primeiros dígitos do seu CPF. Esta é uma mensagem automática, em caso de dúvidas contate o RH. Por favor, confirme o recebimento com um 👍",
            "Prezado(a) {nome}, está disponível seu holerite de {mes_anterior}. Para abrir o documento, utilize os 4 primeiros dígitos do seu CPF como senha. Qualquer dúvida, entre em contato com o Recursos Humanos. Responda \"OK\" quando visualizar! 📄",
            "Oi {nome}! Seu holerite referente ao período de {mes_anterior} já está disponível. A senha de acesso é composta pelos 4 primeiros números do seu CPF. Em caso de dúvidas, procure o setor de RH. Confirme o recebimento respondendo \"Recebi\" ✅",
            "Olá {nome}, encaminhamos o holerite do mês {mes_anterior}. Utilize os 4 primeiros dígitos do CPF para acessar o arquivo. Caso tenha alguma dúvida, favor contatar o departamento de RH. Aguardamos sua confirmação de recebimento! 📩",
            "Bom dia {nome}! Segue em anexo seu contracheque referente a {mes_anterior}. Para acessar, use os 4 primeiros dígitos do CPF como senha. Qualquer questão, estamos à disposição no RH. Por gentileza, reaja com ❤️ ao receber",
            "Oi {nome}, tudo bem? Seu holerite de {mes_anterior} já foi processado e está anexo nesta mensagem. Senha: 4 primeiros números do CPF. Dúvidas? Fale com o RH! Manda um \"Valeu!\" pra confirmar que recebeu 😊",
            "Prezado(a) {nome}, encaminhamos o comprovante de pagamento de {mes_anterior}. O arquivo está protegido com os 4 primeiros dígitos do seu CPF. Para esclarecimentos, procure o departamento pessoal. Confirme o recebimento com 👍 ou \"Recebido\"",
            "Olá {nome}! Disponibilizamos seu holerite do período {mes_anterior}. A senha de acesso corresponde aos 4 primeiros números do CPF cadastrado. Em caso de necessidade, contate o RH. Reaja com ✅ para confirmar que visualizou",
        ],
        'email_subject': 'Holerite referente a {competencia}',
        'email_body': (
            'Olá, {primeiro_nome}.\n\n'
            'Segue em anexo seu holerite referente a {competencia}. '
            'Para abrir o documento, utilize os 4 primeiros dígitos do seu CPF.\n\n' + _EMAIL_SIGNATURE
        ),
    },
    '31': {
        'whatsapp': [
            'Olá {nome}, segue o demonstrativo do adiantamento (1ª parcela) do seu 13º salário de {ano}. A senha para abrir o arquivo são os 4 primeiros dígitos do seu CPF. Esta é uma mensagem automática, em caso de dúvidas contate o RH. Por favor, confirme o recebimento com um 👍',
            'Oi {primeiro_nome}! Em anexo está o demonstrativo da 1ª parcela do seu 13º salário de {ano}. Para abrir, use os 4 primeiros dígitos do seu CPF. Dúvidas, fale com o RH. Confirma o recebimento com um 👍?',
            'Olá {primeiro_nome}, tudo bem? Estamos enviando o demonstrativo do adiantamento do 13º salário de {ano}. Senha: 4 primeiros números do CPF. Mensagem automática; dúvidas, procure o RH. Por favor, confirme o recebimento 😊',
            'Oi {nome}! O demonstrativo da 1ª parcela do seu 13º de {ano} já está disponível e segue anexo. Senha: 4 primeiros números do CPF. Qualquer dúvida, fale com o RH! Manda um "Valeu!" pra confirmar que recebeu 😊',
        ],
        'email_subject': 'Adiantamento do 13º salário {ano} - 1ª parcela',
        'email_body': (
            'Olá, {primeiro_nome}.\n\n'
            'Segue em anexo o demonstrativo do adiantamento (1ª parcela) do seu 13º salário de {ano}. '
            'Para abrir o documento, utilize os 4 primeiros dígitos do seu CPF.\n\n' + _EMAIL_SIGNATURE
        ),
    },
    '32': {
        'whatsapp': [
            'Olá {nome}, segue o demonstrativo da 2ª parcela do seu 13º salário de {ano}. A senha para abrir o arquivo são os 4 primeiros dígitos do seu CPF. Esta é uma mensagem automática, em caso de dúvidas contate o RH. Por favor, confirme o recebimento com um 👍',
            'Oi {primeiro_nome}! Em anexo está o demonstrativo do seu 13º salário de {ano} (2ª parcela). Para abrir, use os 4 primeiros dígitos do seu CPF. Dúvidas, fale com o RH. Confirma o recebimento com um 👍?',
            'Olá {primeiro_nome}, tudo bem? Estamos enviando o demonstrativo da 2ª parcela do 13º salário de {ano}. Senha: 4 primeiros números do CPF. Mensagem automática; dúvidas, procure o RH. Por favor, confirme o recebimento 😊',
            'Oi {nome}! O demonstrativo final do seu 13º de {ano} já está disponível e segue anexo. Senha: 4 primeiros números do CPF. Qualquer dúvida, fale com o RH! Manda um "Valeu!" pra confirmar que recebeu 😊',
        ],
        'email_subject': '13º salário {ano} - 2ª parcela',
        'email_body': (
            'Olá, {primeiro_nome}.\n\n'
            'Segue em anexo o demonstrativo da 2ª parcela do seu 13º salário de {ano}. '
            'Para abrir o documento, utilize os 4 primeiros dígitos do seu CPF.\n\n' + _EMAIL_SIGNATURE
        ),
    },
    '21': {
        'whatsapp': [
            'Olá {nome}, segue seu recibo de férias. A senha para abrir o arquivo são os 4 primeiros dígitos do seu CPF. Esta é uma mensagem automática, em caso de dúvidas contate o RH. Por favor, confirme o recebimento com um 👍',
            'Oi {primeiro_nome}! Em anexo está o seu recibo de férias. Para abrir, use os 4 primeiros dígitos do seu CPF. Dúvidas, fale com o RH. Confirma o recebimento com um 👍?',
            'Olá {primeiro_nome}, tudo bem? Estamos enviando o seu recibo de férias. Senha: 4 primeiros números do CPF. Mensagem automática; dúvidas, procure o RH. Por favor, confirme o recebimento 😊',
            'Oi {nome}! Seu recibo de férias já está disponível e segue anexo. Senha: 4 primeiros números do CPF. Qualquer dúvida, fale com o RH! Boas férias! Manda um "Valeu!" pra confirmar que recebeu 😊',
        ],
        'email_subject': 'Recibo de férias',
        'email_body': (
            'Olá, {primeiro_nome}.\n\n'
            'Segue em anexo o seu recibo de férias. '
            'Para abrir o documento, utilize os 4 primeiros dígitos do seu CPF.\n\nBoas férias!\n\n' + _EMAIL_SIGNATURE
        ),
    },
    '91': {
        'whatsapp': [
            'Olá {nome}, segue o demonstrativo do seu adiantamento salarial de {mes_anterior}. A senha para abrir o arquivo são os 4 primeiros dígitos do seu CPF. Esta é uma mensagem automática, em caso de dúvidas contate o RH. Por favor, confirme o recebimento com um 👍',
            'Oi {primeiro_nome}! Em anexo está o demonstrativo do adiantamento salarial de {mes_anterior}. Para abrir, use os 4 primeiros dígitos do seu CPF. Dúvidas, fale com o RH. Confirma o recebimento com um 👍?',
        ],
        'email_subject': 'Adiantamento salarial referente a {competencia}',
        'email_body': (
            'Olá, {primeiro_nome}.\n\n'
            'Segue em anexo o demonstrativo do seu adiantamento salarial referente a {competencia}. '
            'Para abrir o documento, utilize os 4 primeiros dígitos do seu CPF.\n\n' + _EMAIL_SIGNATURE
        ),
    },
}


def _clean_entry(entry: Dict) -> Dict:
    """Valida e normaliza os textos de um tipo. Lança ValueError se inválido."""
    if not isinstance(entry, dict):
        raise ValueError('Formato de textos inválido')

    whatsapp_raw = entry.get('whatsapp') or []
    if not isinstance(whatsapp_raw, list):
        raise ValueError('Os textos de WhatsApp devem ser uma lista')
    whatsapp: List[str] = [str(text).strip() for text in whatsapp_raw if str(text or '').strip()]
    if len(whatsapp) > MAX_WHATSAPP_TEMPLATES:
        raise ValueError(f'No máximo {MAX_WHATSAPP_TEMPLATES} textos de WhatsApp por tipo')
    if any(len(text) > MAX_WHATSAPP_LENGTH for text in whatsapp):
        raise ValueError(f'Cada texto de WhatsApp pode ter no máximo {MAX_WHATSAPP_LENGTH} caracteres')

    subject = str(entry.get('email_subject') or '').strip()
    body = str(entry.get('email_body') or '').strip()
    if len(subject) > MAX_SUBJECT_LENGTH:
        raise ValueError(f'O assunto do e-mail pode ter no máximo {MAX_SUBJECT_LENGTH} caracteres')
    if '\r' in subject or '\n' in subject:
        raise ValueError('O assunto do e-mail não pode ter quebra de linha')
    if len(body) > MAX_BODY_LENGTH:
        raise ValueError(f'O corpo do e-mail pode ter no máximo {MAX_BODY_LENGTH} caracteres')

    return {'whatsapp': whatsapp, 'email_subject': subject, 'email_body': body}


def _merge_with_defaults(saved: Optional[Dict]) -> Dict[str, Dict]:
    result = copy.deepcopy(DEFAULT_TEMPLATES)
    for code, entry in (saved or {}).items():
        if code not in PAYROLL_TYPES:
            continue
        try:
            result[code] = _clean_entry(entry)
        except ValueError:
            continue
    return result


def get_all_templates(db=None) -> Dict[str, Dict]:
    own_session = db is None
    db = db or SessionLocal()
    try:
        setting = db.query(SystemSetting).filter(SystemSetting.key == SETTING_KEY).first()
        saved = setting.get_value() if setting else None
        return _merge_with_defaults(saved if isinstance(saved, dict) else None)
    finally:
        if own_session:
            db.close()


def save_templates(payroll_type: str, entry: Dict, db=None) -> Dict:
    """Salva os textos de um tipo e retorna o conjunto salvo."""
    if payroll_type not in PAYROLL_TYPES:
        raise ValueError('Tipo de holerite inválido')
    cleaned = _clean_entry(entry)

    own_session = db is None
    db = db or SessionLocal()
    try:
        setting = db.query(SystemSetting).filter(SystemSetting.key == SETTING_KEY).first()
        if not setting:
            setting = SystemSetting(
                key=SETTING_KEY,
                data_type='json',
                category='payroll',
                description='Textos de envio de holerites por tipo (WhatsApp e e-mail)',
                is_public='false',
            )
            db.add(setting)
        current = setting.get_value() if setting.value else None
        current = current if isinstance(current, dict) else {}
        current[payroll_type] = cleaned
        setting.set_value(current)
        db.commit()
        return cleaned
    finally:
        if own_session:
            db.close()


def reset_templates(payroll_type: str, db=None) -> Dict:
    """Remove os textos salvos de um tipo, voltando ao padrão."""
    if payroll_type not in PAYROLL_TYPES:
        raise ValueError('Tipo de holerite inválido')
    own_session = db is None
    db = db or SessionLocal()
    try:
        setting = db.query(SystemSetting).filter(SystemSetting.key == SETTING_KEY).first()
        if setting and setting.value:
            current = setting.get_value()
            if isinstance(current, dict) and payroll_type in current:
                current.pop(payroll_type)
                setting.set_value(current)
                db.commit()
        return copy.deepcopy(DEFAULT_TEMPLATES[payroll_type])
    finally:
        if own_session:
            db.close()
