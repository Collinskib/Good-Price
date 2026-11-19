import base64
import json
import re
import urllib.request
from datetime import datetime
from decimal import Decimal
from urllib.error import HTTPError, URLError

from django.conf import settings
from django.db import transaction
from django.db.models import F

from .models import Wallet, WalletTransaction, PointsTransaction


POINTS_VALUE = Decimal(str(getattr(settings, 'POINTS_VALUE', 1.00)))


class MpesaError(Exception):
    """Custom exception for M-Pesa Daraja API errors."""
    pass


class MpesaGateway:
    """
    Network gateway for Safaricom M-Pesa Daraja API.
    Handles OAuth token generation and STK push initiation (Lipa na M-Pesa online).
    """

    ENVIRONMENT = 'sandbox'
    TRANSACTION_TYPE = 'CustomerBuyGoodsOnline'

    def __init__(self):
        self.environment = getattr(settings, 'MPESA_ENVIRONMENT', self.ENVIRONMENT)
        self.consumer_key = getattr(settings, 'MPESA_CONSUMER_KEY', '')
        self.consumer_secret = getattr(settings, 'MPESA_CONSUMER_SECRET', '')
        self.shortcode = getattr(settings, 'MPESA_TILL_SHORTCODE', '')
        self.passkey = getattr(settings, 'MPESA_PASSKEY', '')
        self.callback_url = getattr(settings, 'MPESA_CALLBACK_URL', '')
        self.transaction_type = getattr(
            settings, 'MPESA_TRANSACTION_TYPE', self.TRANSACTION_TYPE
        )
        self.sandbox_party_a = getattr(
            settings, 'MPESA_SANDBOX_PARTY_A', '254708374149'
        )
        self.base_url = (
            'https://sandbox.safaricom.co.ke'
            if self.environment == 'sandbox'
            else 'https://api.safaricom.co.ke'
        )

    @staticmethod
    def _normalize_phone(phone):
        """
        Normalize a Kenyan mobile number to the 2547XX/2541XX format
        expected by the Daraja API.
        """
        digits = re.sub(r'\D', '', str(phone))
        if digits.startswith('0') and len(digits) == 10 and digits[1] in '17':
            return '254' + digits[1:]
        if digits.startswith('254') and len(digits) == 12 and digits[3] in '17':
            return digits
        if len(digits) == 9 and digits[0] in '17':
            return '254' + digits
        raise MpesaError(
            "Invalid M-Pesa phone number. Use 07XX/01XX, 2547XX/2541XX format."
        )

    def _get_access_token(self):
        """Fetch an OAuth access token from the Daraja API."""
        if not self.consumer_key or not self.consumer_secret:
            raise MpesaError("M-Pesa consumer key and secret are not configured.")

        credentials = base64.b64encode(
            f"{self.consumer_key}:{self.consumer_secret}".encode()
        ).decode('ascii')

        url = f"{self.base_url}/oauth/v1/generate?grant_type=client_credentials"
        request = urllib.request.Request(
            url,
            headers={
                'Authorization': f'Basic {credentials}',
                'Accept': 'application/json',
            }
        )

        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                data = json.loads(response.read().decode('utf-8'))
        except (HTTPError, URLError) as exc:
            raise MpesaError(f"Unable to obtain M-Pesa access token: {exc}") from exc

        token = data.get('access_token')
        if not token:
            raise MpesaError(f"M-Pesa token response missing access_token: {data}")
        return token

    def _generate_password_and_timestamp(self):
        """Generate the Base64 encoded password and timestamp for STK push."""
        if not self.shortcode or not self.passkey:
            raise MpesaError("M-Pesa shortcode or passkey is not configured.")

        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        password_str = f"{self.shortcode}{self.passkey}{timestamp}"
        password = base64.b64encode(password_str.encode()).decode('ascii')
        return password, timestamp

    def _make_request(self, url, payload, access_token=None):
        """Make a JSON POST request to the Daraja API."""
        body = json.dumps(payload).encode('utf-8')
        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        }
        if access_token:
            headers['Authorization'] = f'Bearer {access_token}'

        request = urllib.request.Request(
            url,
            data=body,
            headers=headers,
            method='POST',
        )

        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return json.loads(response.read().decode('utf-8'))
        except HTTPError as exc:
            error_body = exc.read().decode('utf-8', errors='replace')
            try:
                error_data = json.loads(error_body)
            except ValueError:
                error_data = {'error': error_body}
            raise MpesaError(f"M-Pesa API error: {error_data}") from exc
        except (URLError, TimeoutError) as exc:
            raise MpesaError(f"Network error contacting M-Pesa: {exc}") from exc

    def initiate_stk_push(
        self,
        phone_number,
        amount,
        account_reference,
        transaction_desc='',
    ):
        """
        Initiate an M-Pesa STK push request.
        TransactionType and CallBackURL are read from the environment.
        In sandbox, PartyA is set to the fixed Safaricom test MSISDN while
        PhoneNumber is the customer's normalized number. In production,
        both PartyA and PhoneNumber are the customer's number.
        Returns the parsed JSON response from Safaricom.
        """
        phone = self._normalize_phone(phone_number)
        if amount <= 0:
            raise MpesaError("Amount must be greater than zero.")

        password, timestamp = self._generate_password_and_timestamp()
        access_token = self._get_access_token()
        callback = self.callback_url
        if not callback:
            raise MpesaError("M-Pesa callback URL is not configured.")

        party_a = self.sandbox_party_a if self.environment == 'sandbox' else phone

        payload = {
            "BusinessShortCode": self.shortcode,
            "Password": password,
            "Timestamp": timestamp,
            "TransactionType": self.transaction_type,
            "Amount": str(int(round(float(amount)))),
            "PartyA": party_a,
            "PartyB": self.shortcode,
            "PhoneNumber": phone,
            "CallBackURL": callback,
            "AccountReference": str(account_reference)[:20],
            "TransactionDesc": (transaction_desc or 'Payment')[:255],
        }

        url = f"{self.base_url}/mpesa/stkpush/v1/processrequest"
        return self._make_request(url, payload, access_token)

    def query_stk_push(self, checkout_request_id):
        """
        Query the status of a previously initiated STK push.
        """
        if not checkout_request_id:
            raise MpesaError("checkout_request_id is required.")

        password, timestamp = self._generate_password_and_timestamp()
        access_token = self._get_access_token()

        payload = {
            "BusinessShortCode": self.shortcode,
            "Password": password,
            "Timestamp": timestamp,
            "CheckoutRequestID": checkout_request_id,
        }

        url = f"{self.base_url}/mpesa/stkpushquery/v1/query"
        return self._make_request(url, payload, access_token)


class WalletService:
    """
    Service for managing customer wallets and loyalty points.
    """

    @classmethod
    def get_or_create_wallet(cls, user):
        """Get or create a wallet for the user."""
        wallet, _ = Wallet.objects.get_or_create(user=user)
        return wallet

    @classmethod
    def _record_wallet_transaction(cls, wallet, amount, transaction_type, description='', order_reference=''):
        """Create a WalletTransaction record and update the wallet balance."""
        wallet.balance = F('balance') + amount
        wallet.save()
        wallet.refresh_from_db()
        WalletTransaction.objects.create(
            wallet=wallet,
            amount=amount,
            transaction_type=transaction_type,
            description=description,
            order_reference=order_reference
        )
        return wallet

    @classmethod
    def _record_points_transaction(cls, user, points, transaction_type, description='', order_reference=''):
        """Create a PointsTransaction record and update the wallet points."""
        wallet = cls.get_or_create_wallet(user)
        wallet.points = F('points') + points
        wallet.save()
        wallet.refresh_from_db()
        PointsTransaction.objects.create(
            user=user,
            points=points,
            transaction_type=transaction_type,
            description=description,
            order_reference=order_reference
        )
        return wallet

    @classmethod
    def deposit(cls, user, amount, description='Wallet deposit', order_reference=''):
        """Credit the user's wallet (e.g. after a payment gateway deposit)."""
        if amount <= 0:
            raise ValueError("Deposit amount must be greater than zero.")
        wallet = cls.get_or_create_wallet(user)
        return cls._record_wallet_transaction(
            wallet,
            amount,
            WalletTransaction.TransactionType.DEPOSIT,
            description,
            order_reference
        )

    @classmethod
    def pay_with_wallet(cls, user, amount, order_reference=''):
        """Debit the user's wallet for an order payment."""
        if amount <= 0:
            raise ValueError("Payment amount must be greater than zero.")
        wallet = cls.get_or_create_wallet(user)
        if wallet.balance < amount:
            raise ValueError("Insufficient wallet balance.")
        return cls._record_wallet_transaction(
            wallet,
            -amount,
            WalletTransaction.TransactionType.PAYMENT,
            f"Payment for order {order_reference}",
            order_reference
        )

    @classmethod
    def refund(cls, user, amount, description='Refund', order_reference=''):
        """Credit the user's wallet for a refund."""
        if amount <= 0:
            raise ValueError("Refund amount must be greater than zero.")
        wallet = cls.get_or_create_wallet(user)
        return cls._record_wallet_transaction(
            wallet,
            amount,
            WalletTransaction.TransactionType.REFUND,
            description,
            order_reference
        )

    @classmethod
    def add_points(cls, user, points, description='', order_reference=''):
        """Add loyalty points to the user's wallet."""
        if points <= 0:
            raise ValueError("Points to add must be greater than zero.")
        return cls._record_points_transaction(
            user,
            points,
            PointsTransaction.TransactionType.EARN,
            description,
            order_reference
        )

    @classmethod
    def redeem_points(cls, user, points, order_reference=''):
        """Redeem loyalty points into wallet credit (1 point = 1 KES)."""
        if points <= 0:
            raise ValueError("Points to redeem must be greater than zero.")
        wallet = cls.get_or_create_wallet(user)
        if wallet.points < points:
            raise ValueError("Insufficient points balance.")
        
        amount = points * POINTS_VALUE
        
        with transaction.atomic():
            wallet.points = F('points') - points
            wallet.balance = F('balance') + amount
            wallet.save()
            wallet.refresh_from_db()
            
            PointsTransaction.objects.create(
                user=user,
                points=-points,
                transaction_type=PointsTransaction.TransactionType.REDEEM,
                description=f"Redeemed {points} points for KES {amount}",
                order_reference=order_reference
            )
            WalletTransaction.objects.create(
                wallet=wallet,
                amount=amount,
                transaction_type=WalletTransaction.TransactionType.REDEMPTION,
                description=f"Redeemed {points} points",
                order_reference=order_reference
            )
        
        return wallet

    @classmethod
    def award_points_for_order(cls, order):
        """Award 1 point for every KES 100 spent on a paid order."""
        # Avoid double awarding and skip guest orders
        if order.user is None or order.points_earned is not None:
            return
        
        # 1 point per KES spent threshold, rounded down
        points_per_kes = getattr(settings, 'POINTS_PER_KES', 100)
        points = int(order.total // points_per_kes)
        if points <= 0:
            order.points_earned = 0
            order.save()
            return
        
        cls.add_points(
            order.user,
            points,
            description=f"Earned {points} points for order {order.order_number}",
            order_reference=order.order_number
        )
        
        order.points_earned = points
        order.save()
