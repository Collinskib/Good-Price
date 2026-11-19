"""
SMS backend stub for Geopa Phone accessories Kenya platform.
This provides a mock/stub implementation for SMS sending.
In production, this would be replaced with a real SMS gateway integration.
"""
import logging

logger = logging.getLogger(__name__)


def send_sms(phone_number, message, notification_id=None):
    """
    Send an SMS message via the configured backend.
    
    This is a stub implementation that logs the SMS but doesn't actually send it.
    In production, integrate with a real SMS provider like:
    - Twilio
    - African SMS gateways (e.g., Africa's Talking, Safaricom, MTN, Airtel)
    - Other providers
    
    Args:
        phone_number: The recipient's phone number
        message: The SMS message text
        notification_id: Optional ID of the related Notification for tracking
    
    Returns:
        dict: {'success': bool, 'error': str or None, 'provider': str, 'message_id': str or None}
    """
    return get_sms_backend().send(phone_number, message, notification_id)


class BaseSMSBackend:
    """Base class for SMS backends"""
    
    def send(self, phone_number, message, notification_id=None):
        """Send an SMS message"""
        raise NotImplementedError


class MockSMSBackend(BaseSMSBackend):
    """Mock SMS backend for testing"""
    
    def send(self, phone_number, message, notification_id=None):
        logger.info(f"Mock SMS: {phone_number} -> {message[:50]}...")
        return {
            'success': True,
            'error': None,
            'provider': 'mock',
            'message_id': f'mock_{notification_id or "unknown"}'
        }


class RealSMSBackend(BaseSMSBackend):
    """
    Real SMS backend that would integrate with actual providers.
    This is a placeholder - implement with your chosen provider.
    """
    
    def __init__(self, provider='twilio'):
        self.provider = provider
        # Initialize provider SDK here
        # e.g., self.client = twilio.Client(account_sid, auth_token)
    
    def send(self, phone_number, message, notification_id=None):
        """
        Send via real provider.
        Implement based on your chosen SMS gateway.
        """
        # Example for Twilio:
        # try:
        #     message = self.client.messages.create(
        #         body=message,
        #         from_=self.from_number,
        #         to=phone_number
        #     )
        #     return {
        #         'success': True,
        #         'error': None,
        #         'provider': 'twilio',
        #         'message_id': message.sid
        #     }
        # except Exception as e:
        #     return {
        #         'success': False,
        #         'error': str(e),
        #         'provider': 'twilio',
        #         'message_id': None
        #     }
        
        # For now, fall back to mock
        logger.warning("RealSMSBackend.send() not implemented - falling back to mock")
        return MockSMSBackend().send(phone_number, message, notification_id)


class AfricasTalkingSMSBackend(BaseSMSBackend):
    """
    Africa's Talking SMS backend using their REST messaging endpoint
    (no SDK dependency required).
    """

    API_URL = 'https://api.africastalking.com/version1/messaging'
    SANDBOX_URL = 'https://api.sandbox.africastalking.com/version1/messaging'

    def __init__(self, api_key=None, username=None, sender_id=None):
        from django.conf import settings
        self.api_key = api_key or getattr(settings, 'AFRICASTALKING_API_KEY', '')
        self.username = username or getattr(settings, 'AFRICASTALKING_USERNAME', 'sandbox')
        self.sender_id = sender_id if sender_id is not None else getattr(
            settings, 'AFRICASTALKING_SENDER_ID', '')

    @property
    def url(self):
        return self.SANDBOX_URL if self.username == 'sandbox' else self.API_URL

    def send(self, phone_number, message, notification_id=None):
        import requests

        payload = {
            'username': self.username,
            'to': phone_number,
            'message': message,
        }
        if self.sender_id:
            payload['from'] = self.sender_id

        try:
            resp = requests.post(
                self.url,
                data=payload,
                headers={
                    'apiKey': self.api_key,
                    'Accept': 'application/json',
                    'Content-Type': 'application/x-www-form-urlencoded',
                },
                timeout=15,
            )
            data = resp.json() if resp.content else {}
            recipients = (
                data.get('SMSMessageData', {}).get('Recipients') or []
            )
            if resp.status_code == 201 and recipients and \
                    recipients[0].get('status') == 'Success':
                return {
                    'success': True,
                    'error': None,
                    'provider': 'africastalking',
                    'message_id': recipients[0].get('messageId'),
                }
            error = (
                (recipients[0].get('status') if recipients else None)
                or data.get('SMSMessageData', {}).get('Message')
                or f'HTTP {resp.status_code}'
            )
            logger.error("Africa's Talking SMS failed: %s", error)
            return {
                'success': False,
                'error': str(error),
                'provider': 'africastalking',
                'message_id': None,
            }
        except Exception as e:
            logger.exception("Africa's Talking SMS send error")
            return {
                'success': False,
                'error': str(e),
                'provider': 'africastalking',
                'message_id': None,
            }


# Default backend (configure via settings in production)
def get_sms_backend():
    """Get the configured SMS backend"""
    from django.conf import settings
    if getattr(settings, 'SMS_BACKEND', 'mock') == 'africastalking':
        return AfricasTalkingSMSBackend()
    return MockSMSBackend()
