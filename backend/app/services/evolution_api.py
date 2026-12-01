import requests
import base64
import mimetypes
import os
import time
import random
import logging
from typing import Optional, Dict, Any
from ..core.config import settings
from .phone_validator import PhoneValidator
from .payroll_types import build_replacements, render_template

logger = logging.getLogger(__name__)

class EvolutionAPIService:
    """Serviço para comunicação com a Evolution API"""

    def __init__(self, instance_name: str = None):
        """
        Inicializa serviço para uma instância específica

        Args:
            instance_name: Nome da instância. Se None, usa settings.EVOLUTION_INSTANCE_NAME
        """
        self.server_url = settings.EVOLUTION_SERVER_URL.rstrip('/') if settings.EVOLUTION_SERVER_URL else None
        self.api_key = settings.EVOLUTION_API_KEY
        self.instance_name = instance_name or settings.EVOLUTION_INSTANCE_NAME
        self.headers = {
            "Content-Type": "application/json",
            "apikey": self.api_key
        } if self.api_key else None

        if not all([self.server_url, self.api_key, self.instance_name]):
            logger.warning(f"Configurações da Evolution API incompletas para instância {self.instance_name}")

    def _add_random_delay(self, base_delay: int = 30, variation: int = 10):
        """Adiciona delay aleatório entre envios"""
        delay = base_delay + random.uniform(-variation, variation)
        logger.info(f"Aguardando {delay:.1f} segundos...")
        time.sleep(delay)

    def _file_to_base64(self, file_path: str) -> Optional[str]:
        """Converte arquivo para base64"""
        try:
            with open(file_path, "rb") as file:
                return base64.b64encode(file.read()).decode('utf-8')
        except Exception as e:
            logger.error(f"Erro ao converter arquivo para base64: {e}")
            return None

    async def check_instance_status(self) -> bool:
        """Verifica se a instância está conectada"""
        if not self.headers:
            logger.warning("Headers da Evolution API não configurados")
            return False

        try:
            url = f"{self.server_url}/instance/connectionState/{self.instance_name}"
            logger.info(f"Verificando status da instância: {url}")

            response = requests.get(url, headers=self.headers, timeout=10)
            response.raise_for_status()

            result = response.json()
            logger.info(f"Resposta da API: {result}")

            status = result.get('instance', {}).get('state', 'unknown')
            logger.info(f"Status da instância: {status}")

            is_connected = status in ['open', 'connected']
            logger.info(f"Instância conectada: {is_connected}")

            return is_connected

        except Exception as e:
            logger.error(f"Erro ao verificar status da instância: {e}")
            import traceback
            traceback.print_exc()
            return False

    async def send_presence(self, phone: str, presence_type: str = "composing", delay: int = 5000) -> Dict[str, Any]:
        """
        Envia presença (digitando/gravando) para simular comportamento humano

        Args:
            phone: Número do telefone no formato internacional
            presence_type: Tipo de presença - "composing" (digitando), "recording" (gravando áudio),
                          "paused" (pausado), "available" (disponível)
            delay: Tempo em milissegundos que a presença ficará ativa (padrão: 5000ms = 5s)

        Returns:
            Dict com success (bool) e message (str)
        """
        if not self.headers:
            logger.warning("Headers da Evolution API não configurados")
            return {"success": False, "message": "API não configurada"}

        try:
            url = f"{self.server_url}/chat/sendPresence/{self.instance_name}"

            # Formatar número no padrão WhatsApp se necessário
            formatted_phone = phone
            if '@' not in phone:
                # Remover caracteres não numéricos
                clean_phone = ''.join(filter(str.isdigit, phone))
                # Adicionar @s.whatsapp.net
                formatted_phone = f"{clean_phone}@s.whatsapp.net"

            payload = {
                "number": formatted_phone,
                "options": {
                    "delay": delay,
                    "presence": presence_type
                }
            }

            logger.info(f"Enviando presença '{presence_type}' para {formatted_phone} ({delay}ms)")

            response = requests.post(url, headers=self.headers, json=payload, timeout=15)
            response.raise_for_status()

            return {
                "success": True,
                "message": f"Presença '{presence_type}' enviada com sucesso"
            }

        except requests.exceptions.RequestException as e:
            logger.error(f"Erro ao enviar presença: {e}")
            return {
                "success": False,
                "message": f"Erro ao enviar presença: {str(e)}"
            }
        except Exception as e:
            logger.error(f"Erro inesperado ao enviar presença: {e}")
            return {
                "success": False,
                "message": f"Erro inesperado: {str(e)}"
            }

    async def send_payroll_message(self, phone: str, employee_name: str,
                                 file_path: str, month_year: str,
                                 message_template: str = None,
                                 payroll_type: str = None) -> Dict[str, Any]:
        """
        Envia holerite em uma única mensagem (otimizado)

        Returns:
            Dict com success (bool) e message (str)
        """
        try:
            # 🔍 VERIFICAR CONEXÃO ANTES DE ENVIAR
            logger.info(f"🔍 Verificando conexão da instância {self.instance_name}...")
            is_connected = await self.check_instance_status()
            if not is_connected:
                error_msg = f"❌ Instância {self.instance_name} não está conectada ao WhatsApp"
                logger.error(error_msg)
                return {"success": False, "message": error_msg}

            logger.info(f"✅ Instância {self.instance_name} conectada e pronta")

            if not os.path.exists(file_path):
                return {"success": False, "message": "Arquivo não encontrado"}

            # Converter arquivo para base64
            base64_content = self._file_to_base64(file_path)
            if not base64_content:
                return {"success": False, "message": "Erro ao processar arquivo"}

            # Mensagem: usar template customizada ou padrão
            replacements = build_replacements(employee_name, month_year, payroll_type)
            if message_template:
                caption = render_template(message_template, replacements)
            else:
                caption = render_template(
                    "Olá {nome}, segue seu {tipo} referente a {competencia}. "
                    "A senha para abrir o arquivo são os 4 primeiros dígitos do seu CPF. "
                    "Esta é uma mensagem automática, em caso de dúvidas contate o RH. "
                    "Por favor, confirme o recebimento com um 👍",
                    replacements,
                )

            url = f"{self.server_url}/message/sendMedia/{self.instance_name}"

            payload = {
                "number": phone,
                "mediatype": "document",
                "mimetype": mimetypes.guess_type(file_path)[0] or "application/pdf",
                "caption": caption,
                "media": base64_content,
                "fileName": os.path.basename(file_path),
                "delay": 0
            }

            # Tentar envio com retry
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    logger.info(f"📤 Tentativa {attempt + 1}/{max_retries} de envio para {phone}")

                    response = requests.post(url, headers=self.headers, json=payload, timeout=60)
                    response.raise_for_status()

                    result = response.json()
                    message_id = result.get('key', {}).get('id', 'N/A')

                    # Log detalhado do sucesso
                    logger.info(f"✅ Holerite enviado com sucesso!")
                    logger.info(f"   📱 Telefone: {phone}")
                    logger.info(f"   🆔 Message ID: {message_id}")
                    logger.info(f"   📄 Arquivo: {os.path.basename(file_path)}")
                    logger.info(f"   ⏱️  Tentativa: {attempt + 1}")

                    return {
                        "success": True,
                        "message": f"Holerite enviado com sucesso. ID: {message_id}",
                        "message_id": message_id
                    }

                except requests.exceptions.HTTPError as e:
                    status_code = e.response.status_code
                    logger.error(f"❌ Erro HTTP {status_code} na tentativa {attempt + 1}")

                    if status_code == 429:  # Rate limit
                        logger.warning(f"⚠️  Rate limit atingido. Aguardando 60s...")
                        time.sleep(60)
                        continue
                    elif status_code in [401, 403]:
                        error_msg = f"Erro de autenticação ({status_code}). Verifique API key"
                        logger.error(f"❌ {error_msg}")
                        return {"success": False, "message": error_msg}
                    elif status_code == 404:
                        error_msg = f"Instância {self.instance_name} não encontrada"
                        logger.error(f"❌ {error_msg}")
                        return {"success": False, "message": error_msg}
                    else:
                        if attempt < max_retries - 1:
                            logger.warning(f"⏳ Aguardando 30s antes de tentar novamente...")
                            time.sleep(30)
                            continue
                        return {"success": False, "message": f"Erro HTTP: {status_code}"}

                except requests.exceptions.Timeout:
                    logger.error(f"⏱️  Timeout na tentativa {attempt + 1}")
                    if attempt < max_retries - 1:
                        logger.warning(f"⏳ Aguardando 20s antes de tentar novamente...")
                        time.sleep(20)
                        continue
                    return {"success": False, "message": "Timeout: servidor não respondeu a tempo"}

                except Exception as e:
                    logger.error(f"❌ Erro inesperado na tentativa {attempt + 1}: {str(e)}")
                    if attempt < max_retries - 1:
                        logger.warning(f"⏳ Aguardando 30s antes de tentar novamente...")
                        time.sleep(30)
                        continue
                    return {"success": False, "message": f"Erro inesperado: {str(e)}"}

            return {"success": False, "message": f"Falha após {max_retries} tentativas"}

        except Exception as e:
            logger.error(f"Erro ao enviar holerite: {e}")
            return {"success": False, "message": f"Erro interno: {str(e)}"}

    async def send_communication_message(self, phone: str, message_text: str = None,
                                       file_path: str = None) -> Dict[str, Any]:
        """
        Envia comunicado (texto e/ou arquivo)
        Se houver arquivo + texto, envia TUDO EM UMA ÚNICA MENSAGEM (arquivo com legenda)

        Returns:
            Dict com success (bool) e message (str)
        """
        try:
            # 🔍 VERIFICAR CONEXÃO ANTES DE ENVIAR
            logger.info(f"🔍 Verificando conexão da instância {self.instance_name}...")
            is_connected = await self.check_instance_status()
            if not is_connected:
                error_msg = f"❌ Instância {self.instance_name} não está conectada ao WhatsApp"
                logger.error(error_msg)
                return {"success": False, "message": error_msg}

            logger.info(f"✅ Instância {self.instance_name} conectada e pronta")

            # Caso 1: Arquivo + Texto → enviar arquivo com legenda
            if file_path and os.path.exists(file_path) and message_text and message_text.strip():
                logger.info(f"📎 Enviando arquivo com legenda (texto + anexo em 1 mensagem)")
                return await self._send_media_message(phone, file_path, caption=message_text.strip())

            # Caso 2: Apenas arquivo → enviar arquivo sem legenda
            elif file_path and os.path.exists(file_path):
                logger.info(f"📎 Enviando apenas arquivo")
                return await self._send_media_message(phone, file_path, caption=None)

            # Caso 3: Apenas texto → enviar mensagem simples
            elif message_text and message_text.strip():
                logger.info(f"💬 Enviando apenas mensagem de texto")
                return await self._send_text_message(phone, message_text.strip())

            # Caso 4: Nada fornecido
            else:
                return {"success": False, "message": "Nenhum conteúdo para enviar"}

        except Exception as e:
            logger.error(f"Erro ao enviar comunicado: {e}")
            return {"success": False, "message": f"Erro interno: {str(e)}"}

    async def _send_text_message(self, phone: str, text: str) -> Dict[str, Any]:
        """Envia mensagem de texto simples"""
        try:
            url = f"{self.server_url}/message/sendText/{self.instance_name}"
            payload = {"number": phone, "text": text, "delay": 0}

            response = requests.post(url, headers=self.headers, json=payload, timeout=30)
            response.raise_for_status()

            result = response.json()
            message_id = result.get('key', {}).get('id', 'N/A')

            return {"success": True, "message": f"Mensagem enviada. ID: {message_id}"}

        except Exception as e:
            return {"success": False, "message": f"Erro ao enviar mensagem: {str(e)}"}

    async def _send_media_message(self, phone: str, file_path: str, caption: str = None) -> Dict[str, Any]:
        """Envia arquivo de mídia"""
        try:
            base64_content = self._file_to_base64(file_path)
            if not base64_content:
                return {"success": False, "message": "Erro ao processar arquivo"}

            # Determinar tipo de mídia
            file_extension = os.path.splitext(file_path)[1].lower()
            media_type = "image" if file_extension in ['.jpg', '.jpeg', '.png', '.gif'] else "document"

            url = f"{self.server_url}/message/sendMedia/{self.instance_name}"
            payload = {
                "number": phone,
                "mediatype": media_type,
                "mimetype": mimetypes.guess_type(file_path)[0] or "application/octet-stream",
                "caption": caption or "",
                "media": base64_content,
                "fileName": os.path.basename(file_path),
                "delay": 0
            }

            response = requests.post(url, headers=self.headers, json=payload, timeout=60)
            response.raise_for_status()

            result = response.json()
            message_id = result.get('key', {}).get('id', 'N/A')

            return {"success": True, "message": f"Arquivo enviado. ID: {message_id}", "message_id": message_id}

        except requests.exceptions.HTTPError as e:
            status_code = e.response.status_code if e.response is not None else "N/A"
            response_text = ""
            try:
                if e.response is not None:
                    response_text = (e.response.text or "").strip()
            except Exception:
                response_text = ""

            details = f"HTTP {status_code}"
            if response_text:
                details = f"{details} - {response_text[:500]}"

            return {"success": False, "message": f"Erro ao enviar arquivo: {details}"}
        except Exception as e:
            return {"success": False, "message": f"Erro ao enviar arquivo: {str(e)}"}
