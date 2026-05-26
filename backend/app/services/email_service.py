import logging
import asyncio
import os
from typing import Dict, Any, Optional
from app.core.config import settings
from uuid import UUID

# Clear proxy environment variables to prevent connection issues with email providers
os.environ.pop("https_proxy", None)
os.environ.pop("http_proxy", None)
os.environ.pop("HTTPS_PROXY", None)
os.environ.pop("HTTP_PROXY", None)
os.environ["NO_PROXY"] = "api.resend.com,api.sendgrid.com"

logger = logging.getLogger(__name__)

try:
    from sendgrid import SendGridAPIClient
    from sendgrid.helpers.mail import Mail
    SENDGRID_AVAILABLE = True
except ImportError:
    SendGridAPIClient = None
    Mail = None
    SENDGRID_AVAILABLE = False
    logger.warning("SendGrid library not installed. Email service will use simulated sending.")

try:
    import boto3
    from botocore.exceptions import ClientError
    SES_AVAILABLE = True
except ImportError:
    boto3 = None
    ClientError = None
    SES_AVAILABLE = False
    logger.warning("Boto3 library not installed. SES email service will not be available.")

try:
    import httpx
    LAMBDA_HTTP_AVAILABLE = True
except ImportError:
    httpx = None
    LAMBDA_HTTP_AVAILABLE = False
    logger.warning("httpx library not installed. Lambda HTTP integration will not be available.")

try:
    import resend
    RESEND_AVAILABLE = True
except ImportError:
    resend = None
    RESEND_AVAILABLE = False
    logger.warning("Resend library not installed. Resend email service will not be available.")

class EmailService:
    def __init__(self, db_service=None):
        self.sg_client = None
        self.ses_client = None
        self.resend_api_key = None
        self.email_provider = "sendgrid"
        self.enabled = False
        self.db = db_service
        self._lambda_client = None
        self._initialize_client()

    def _initialize_client(self):
        if settings.EMAIL_PROVIDER == "resend":
            self.email_provider = "resend"
            self._initialize_resend_client()
        elif settings.EMAIL_PROVIDER == "ses-lambda":
            self.email_provider = "ses-lambda"
            self._initialize_lambda_client()
        elif settings.EMAIL_PROVIDER == "ses":
            self.email_provider = "ses"
            self._initialize_ses_client()
        elif settings.EMAIL_PROVIDER == "sendgrid":
            self.email_provider = "sendgrid"
            self._initialize_sendgrid_client()
        else:
            if RESEND_AVAILABLE and settings.RESEND_API_KEY:
                self.email_provider = "resend"
                self._initialize_resend_client()
            elif SES_AVAILABLE and settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY and settings.AWS_REGION:
                self.email_provider = "ses"
                self._initialize_ses_client()
            elif SENDGRID_AVAILABLE and settings.SENDGRID_API_KEY:
                self.email_provider = "sendgrid"
                self._initialize_sendgrid_client()
            elif LAMBDA_HTTP_AVAILABLE and settings.LAMBDA_EMAIL_ENDPOINT:
                self.email_provider = "ses-lambda"
                self._initialize_lambda_client()
            else:
                logger.warning("No email provider configured. Email service will use simulated sending.")
                self.enabled = False

    def _initialize_sendgrid_client(self):
        if not SENDGRID_AVAILABLE:
            logger.warning("SendGrid library not installed. Trying alternative providers.")
            return

        if settings.SENDGRID_API_KEY:
            try:
                self.sg_client = SendGridAPIClient(api_key=settings.SENDGRID_API_KEY)
                self.enabled = True
                logger.info("SendGrid client initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize SendGrid client: {e}")
                self.enabled = False
        else:
            logger.warning("SendGrid API key not found.")

    def _initialize_ses_client(self):
        if not SES_AVAILABLE:
            logger.warning("Boto3 library not installed. Cannot use SES.")
            return

        if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY and settings.AWS_REGION:
            try:
                self.ses_client = boto3.client(
                    'ses',
                    region_name=settings.AWS_REGION,
                    aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                    aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
                )
                self.enabled = True
                logger.info("SES client initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize SES client: {e}")
                self.enabled = False
        else:
            logger.warning("AWS credentials not found for SES.")

    def _initialize_lambda_client(self):
        if not LAMBDA_HTTP_AVAILABLE:
            logger.warning("httpx library not installed. Cannot use Lambda HTTP integration.")
            return

        if settings.LAMBDA_EMAIL_ENDPOINT:
            try:
                self._lambda_client = httpx.AsyncClient(
                    timeout=30.0,
                    trust_env=False
                )
                self.enabled = True
                logger.info("Lambda email service configured successfully (async client)")
            except Exception as e:
                logger.error(f"Failed to initialize Lambda email service: {e}")
                self.enabled = False
        else:
            logger.warning("Lambda email endpoint not configured.")

    def _initialize_resend_client(self):
        if not RESEND_AVAILABLE:
            logger.warning("Resend library not installed. Cannot use Resend.")
            return

        if settings.RESEND_API_KEY:
            try:
                resend.api_key = settings.RESEND_API_KEY
                self.resend_api_key = settings.RESEND_API_KEY
                self.enabled = True
                logger.info("Resend client initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize Resend client: {e}")
                self.enabled = False
        else:
            logger.warning("Resend API key not found.")

    async def send_email(self, from_email: str, to_emails: str, subject: str, content: str,
                   cc_emails: Optional[str] = None, bcc_emails: Optional[str] = None,
                   reply_to: Optional[str] = None) -> Dict[str, Any]:
        if not self.enabled:
            logger.info(f"Simulating email send: from {from_email} to {to_emails}")
            return {
                "status": "success",
                "message": "Email sent successfully (simulated)",
                "message_id": "simulated_message_id",
                "provider": "simulated"
            }

        if self.email_provider == "resend":
            return await self._send_with_resend(from_email, to_emails, subject, content, cc_emails, bcc_emails, reply_to)
        elif self.email_provider == "ses-lambda":
            return await self._send_with_lambda(from_email, to_emails, subject, content, cc_emails, bcc_emails, reply_to)
        elif self.email_provider == "ses":
            return await self._send_with_ses(from_email, to_emails, subject, content, cc_emails, bcc_emails, reply_to)
        else:
            return await self._send_with_sendgrid(from_email, to_emails, subject, content, cc_emails, bcc_emails, reply_to)

    async def send_personalized_email(self, customer_id: str, store_id: str, personalization: Dict[str, Any]) -> Dict[str, Any]:
        customer = await self.db.get_customer(UUID(customer_id))
        store = await self.db.get_store(UUID(store_id))

        if not customer or not store:
            return {
                "status": "error",
                "message": "Customer or store not found",
                "error_details": "Missing customer or store data"
            }

        to_email = customer.get("email")
        if not to_email:
            return {
                "status": "error",
                "message": "Customer email not found",
                "error_details": "No email address for customer"
            }

        from_email = store.get("from_email", settings.DEFAULT_FROM_EMAIL)

        subject = self._generate_personalized_subject(personalization, store, customer)
        content = self._generate_personalized_content(personalization, store, customer)

        return await self.send_email(
            from_email=from_email,
            to_emails=to_email,
            subject=subject,
            content=content
        )

    def _generate_personalized_subject(self, personalization: Dict[str, Any], store: Dict, customer: Dict) -> str:
        segment = personalization.get("segment", "default")
        tone = personalization.get("tone", "professional")

        subject_templates = {
            "high_value_engaged": f"Special offer just for you, {customer.get('first_name', '')}!",
            "medium_value_engaged": f"We've got something special for you at {store.get('name', 'our store')}!",
            "low_value_active": f"Don't miss out on these deals, {customer.get('first_name', '')}!",
            "fatigued": f"We miss you, {customer.get('first_name', '')}!",
            "inactive": f"It's been a while, {customer.get('first_name', '')}!",
            "default": f"Something special from {store.get('name', 'our store')}!"
        }

        return subject_templates.get(segment, subject_templates["default"])

    def _generate_personalized_content(self, personalization: Dict[str, Any], store: Dict, customer: Dict) -> str:
        segment = personalization.get("segment", "default")
        tone = personalization.get("tone", "professional")
        discount = personalization.get("discount_suggestion", 0)

        content_parts = []

        opening_templates = {
            "premium": f"<h2>Dear Valued Customer,</h2>",
            "friendly": f"<h2>Hi {customer.get('first_name', 'there')},</h2>",
            "encouraging": f"<h2>Hello {customer.get('first_name', 'there')},</h2>",
            "apologetic": f"<h2>We hope you're doing well,</h2>",
            "reconnect": f"<h2>Long time no see!</h2>",
            "professional": f"<h2>Hello,</h2>"
        }

        content_parts.append(opening_templates.get(tone, opening_templates["professional"]))

        if segment == "high_value_engaged":
            content_parts.append(f"<p>As one of our most valued customers, we wanted to share an exclusive offer with you!</p>")
        elif segment == "medium_value_engaged":
            content_parts.append(f"<p>We noticed you haven't visited us recently. Here's a special offer to welcome you back!</p>")
        elif segment == "low_value_active":
            content_parts.append(f"<p>We'd love to have you as a customer. Here's a great deal to get you started!</p>")
        elif segment == "fatigued":
            content_parts.append(f"<p>We realize we might have been contacting you too frequently. We'd love to win you back with this special offer!</p>")
        elif segment == "inactive":
            content_parts.append(f"<p>It's been a while since your last visit. We've got some exciting new products and a special offer for you!</p>")
        else:
            content_parts.append(f"<p>We have something special just for you!</p>")

        if discount > 0:
            content_parts.append(f"<p><strong>Enjoy {discount}% off your next purchase!</strong></p>")

        content_parts.append(f"<p>Visit us at <a href='{store.get('domain', '#')}'>{store.get('name', 'our store')}</a></p>")

        content_parts.append(f"<p>Best regards,<br/>{store.get('name', 'The Team')}</p>")

        return "<div style='font-family: Arial, sans-serif; max-width: 600px;'>" + "".join(content_parts) + "</div>"

    async def _send_with_lambda(self, from_email: str, to_emails: str, subject: str, content: str,
                         cc_emails: Optional[str] = None, bcc_emails: Optional[str] = None,
                         reply_to: Optional[str] = None) -> Dict[str, Any]:
        try:
            if not self._lambda_client:
                return {
                    "status": "error",
                    "message": "Lambda HTTP client not available",
                    "provider": "ses-lambda"
                }

            payload = {
                "from_email": from_email,
                "to_emails": to_emails if isinstance(to_emails, list) else [to_emails],
                "subject": subject,
                "content": content,
                "region": settings.AWS_REGION
            }

            if cc_emails:
                payload["cc_emails"] = cc_emails if isinstance(cc_emails, list) else [cc_emails]
            if bcc_emails:
                payload["bcc_emails"] = bcc_emails if isinstance(bcc_emails, list) else [bcc_emails]
            if reply_to:
                payload["reply_to"] = reply_to

            response = await self._lambda_client.post(
                settings.LAMBDA_EMAIL_ENDPOINT,
                json=payload
            )

            if response.status_code == 200:
                result = response.json()
                message_id = result.get("message_id", "unknown")
                logger.info(f"Email sent successfully via Lambda. Message ID: {message_id}")
                return {
                    "status": "success",
                    "message": result.get("message", "Email sent successfully via Lambda"),
                    "message_id": message_id,
                    "provider": "ses-lambda"
                }
            else:
                error_result = response.json() if response.content else {"message": f"HTTP {response.status_code}"}
                logger.error(f"Failed to send email via Lambda: {error_result}")
                return {
                    "status": "error",
                    "message": f"Failed to send email via Lambda: {error_result.get('message', 'Unknown error')}",
                    "error_details": error_result.get("error_details", "No error details"),
                    "provider": "ses-lambda"
                }

        except httpx.ConnectTimeout:
            logger.error("Lambda function request timed out")
            return {
                "status": "error",
                "message": "Lambda function request timed out",
                "error_details": "Connection timeout after 30 seconds",
                "provider": "ses-lambda"
            }
        except httpx.RequestError as e:
            logger.error(f"Failed to send email via Lambda: {e}")
            return {
                "status": "error",
                "message": f"Failed to send email via Lambda: {str(e)}",
                "error_details": str(e),
                "provider": "ses-lambda"
            }
        except Exception as e:
            logger.error(f"Failed to send email via Lambda: {e}")
            return {
                "status": "error",
                "message": f"Failed to send email via Lambda: {str(e)}",
                "error_details": str(e),
                "provider": "ses-lambda"
            }

    async def _send_with_ses(self, from_email: str, to_emails: str, subject: str, content: str,
                      cc_emails: Optional[str] = None, bcc_emails: Optional[str] = None,
                      reply_to: Optional[str] = None) -> Dict[str, Any]:
        def _sync_ses_send():
            message = {
                'Subject': {
                    'Data': subject,
                    'Charset': 'UTF-8'
                },
                'Body': {
                    'Html': {
                        'Data': content,
                        'Charset': 'UTF-8'
                    }
                }
            }

            destination = {
                'ToAddresses': [to_emails] if isinstance(to_emails, str) else to_emails
            }

            if cc_emails:
                if isinstance(cc_emails, str):
                    destination['CcAddresses'] = [cc_emails]
                else:
                    destination['CcAddresses'] = cc_emails

            if bcc_emails:
                if isinstance(bcc_emails, str):
                    destination['BccAddresses'] = [bcc_emails]
                else:
                    destination['BccAddresses'] = bcc_emails

            send_args = {
                'Source': from_email,
                'Destination': destination,
                'Message': message
            }

            if reply_to:
                send_args['ReplyToAddresses'] = [reply_to]

            return self.ses_client.send_email(**send_args)

        try:
            response = await asyncio.to_thread(_sync_ses_send)

            message_id = response['MessageId']
            logger.info(f"Email sent successfully via SES. Message ID: {message_id}")
            return {
                "status": "success",
                "message": "Email sent successfully via SES",
                "message_id": message_id,
                "provider": "ses"
            }

        except ClientError as e:
            error_code = e.response['Error']['Code']
            error_message = e.response['Error']['Message']
            logger.error(f"Failed to send email via SES: {error_code} - {error_message}")
            return {
                "status": "error",
                "message": f"Failed to send email via SES: {error_code}",
                "error_details": error_message,
                "provider": "ses"
            }
        except Exception as e:
            logger.error(f"Failed to send email via SES: {e}")
            return {
                "status": "error",
                "message": f"Failed to send email via SES: {str(e)}",
                "error_details": str(e),
                "provider": "ses"
            }

    async def _send_with_sendgrid(self, from_email: str, to_emails: str, subject: str, content: str,
                           cc_emails: Optional[str] = None, bcc_emails: Optional[str] = None,
                           reply_to: Optional[str] = None) -> Dict[str, Any]:
        def _sync_sendgrid_send():
            message = Mail(
                from_email=from_email,
                to_emails=to_emails,
                subject=subject,
                html_content=content
            )

            if reply_to:
                from sendgrid.helpers.mail import ReplyTo
                message.reply_to = ReplyTo(reply_to)

            if cc_emails:
                message.cc = cc_emails
            if bcc_emails:
                message.bcc = bcc_emails

            return self.sg_client.send(message)

        try:
            try:
                response = await asyncio.to_thread(_sync_sendgrid_send)

                message_id = 'unknown'
                status_code = 'unknown'
                try:
                    if hasattr(response, 'headers') and response.headers:
                        message_id = response.headers.get('X-Message-Id', 'unknown')
                    if hasattr(response, 'status_code'):
                        status_code = response.status_code
                except Exception as e:
                    logger.warning(f"Could not extract message ID or status code: {e}")
                    message_id = 'unknown'
                    status_code = 'unknown'

                logger.info(f"Email sent successfully via SendGrid. Message ID: {message_id}")
                return {
                    "status": "success",
                    "message": "Email sent successfully via SendGrid",
                    "message_id": message_id,
                    "status_code": status_code,
                    "provider": "sendgrid"
                }
            except Exception as send_error:
                error_msg = str(send_error)
                logger.error(f"Failed to send email through SendGrid: {error_msg}")

                if "WinError 10054" in error_msg or "ConnectionResetError" in error_msg:
                    logger.error("This appears to be a network connectivity issue. Possible causes:")
                    logger.error("1. Antivirus/firewall blocking Python network access")
                    logger.error("2. Corporate proxy interfering with connection")
                    logger.error("3. Windows security policies restricting network access")
                    logger.error("Try adding Python to your antivirus exception list or test from a different network.")

                return {
                    "status": "error",
                    "message": f"Failed to send email through SendGrid: {error_msg}",
                    "error_details": error_msg,
                    "provider": "sendgrid"
                }

        except Exception as e:
            logger.error(f"Failed to send email: {e}")
            return {
                "status": "error",
                "message": f"Failed to send email: {str(e)}",
                "error_details": str(e),
                "provider": "sendgrid"
            }

    async def _send_with_resend(self, from_email: str, to_emails: str, subject: str, content: str,
                         cc_emails: Optional[str] = None, bcc_emails: Optional[str] = None,
                         reply_to: Optional[str] = None) -> Dict[str, Any]:
        def _sync_resend_send():
            if not RESEND_AVAILABLE:
                return None

            to_list = [to_emails] if isinstance(to_emails, str) else to_emails

            params = {
                "from": from_email,
                "to": to_list,
                "subject": subject,
                "html": content,
            }

            if reply_to:
                params["reply_to"] = reply_to

            if cc_emails:
                cc_list = [cc_emails] if isinstance(cc_emails, str) else cc_emails
                params["cc"] = cc_list

            if bcc_emails:
                bcc_list = [bcc_emails] if isinstance(bcc_emails, str) else bcc_emails
                params["bcc"] = bcc_list

            return resend.Emails.send(params)

        try:
            response = await asyncio.to_thread(_sync_resend_send)

            if response is None:
                return {
                    "status": "error",
                    "message": "Resend library not available",
                    "provider": "resend"
                }

            message_id = response.get('id', 'unknown')
            logger.info(f"Email sent successfully via Resend. Message ID: {message_id}")
            return {
                "status": "success",
                "message": "Email sent successfully via Resend",
                "message_id": message_id,
                "provider": "resend"
            }

        except Exception as e:
            error_msg = str(e)
            logger.error(f"Failed to send email via Resend: {error_msg}")
            return {
                "status": "error",
                "message": f"Failed to send email via Resend: {error_msg}",
                "error_details": error_msg,
                "provider": "resend"
            }

    def is_enabled(self) -> bool:
        return self.enabled

email_service = EmailService()
