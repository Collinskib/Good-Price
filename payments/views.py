from decimal import Decimal

from django.conf import settings
from django.core.paginator import Paginator
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from datetime import datetime
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import ValidationError

from accounts.permissions import IsPlatformAdmin
from orders.models import Order, Payment
from .models import Wallet, WalletTransaction, PointsTransaction, MpesaTransaction
from .serializers import (
    WalletSerializer,
    WalletTransactionSerializer,
    PointsTransactionSerializer,
    DepositSerializer,
    RedeemPointsSerializer,
    UnifiedTransactionSerializer,
)
from .services import WalletService, MpesaGateway, MpesaError


class WalletDetailView(APIView):
    """
    GET /payments/wallet/ - Get current user's wallet balance and points.
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        wallet = WalletService.get_or_create_wallet(request.user)
        serializer = WalletSerializer(wallet)
        return Response(serializer.data)


class WalletTransactionsView(APIView):
    """
    GET /payments/wallet/transactions/ - List wallet transactions.
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        wallet = WalletService.get_or_create_wallet(request.user)
        transactions = wallet.transactions.all()
        serializer = WalletTransactionSerializer(transactions, many=True)
        return Response(serializer.data)


class PointsTransactionsView(APIView):
    """
    GET /payments/points/transactions/ - List points transactions.
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        transactions = PointsTransaction.objects.filter(user=request.user)
        serializer = PointsTransactionSerializer(transactions, many=True)
        return Response(serializer.data)


class DepositView(APIView):
    """
    POST /payments/wallet/deposit/ - Credit the user's wallet.
    In production this will be called by a payment gateway after a successful deposit.
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        serializer = DepositSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        amount = serializer.validated_data['amount']
        description = serializer.validated_data.get('description', 'Wallet deposit')
        
        try:
            wallet = WalletService.deposit(
                request.user,
                amount,
                description=description
            )
        except ValueError as e:
            raise ValidationError(str(e))
        
        return Response(WalletSerializer(wallet).data, status=status.HTTP_201_CREATED)


class RedeemPointsView(APIView):
    """
    POST /payments/wallet/redeem-points/ - Redeem loyalty points into wallet credit.
    1 point = 1 KES.
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        serializer = RedeemPointsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        points = serializer.validated_data['points']
        
        try:
            wallet = WalletService.redeem_points(request.user, points)
        except ValueError as e:
            raise ValidationError(str(e))
        
        return Response(WalletSerializer(wallet).data)


class MpesaCallbackView(APIView):
    """
    POST /payments/mpesa/callback/ - Receive the Daraja STK push callback.
    M-Pesa sends this server-to-server; it must be open to unauthenticated requests.
    """
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        payload = request.data
        stk_callback = payload.get('Body', {}).get('stkCallback', {})
        checkout_request_id = stk_callback.get('CheckoutRequestID')

        if not checkout_request_id:
            return Response(
                {'error': 'Invalid callback payload: missing CheckoutRequestID'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            transaction = MpesaTransaction.objects.get(checkout_request_id=checkout_request_id)
        except MpesaTransaction.DoesNotExist:
            return Response(
                {'error': 'Transaction not found'},
                status=status.HTTP_404_NOT_FOUND
            )

        transaction.raw_callback = payload
        result_code = str(stk_callback.get('ResultCode', ''))
        result_desc = stk_callback.get('ResultDesc', '')
        transaction.result_code = result_code
        transaction.result_desc = result_desc

        if result_code == '0':
            metadata = {
                item['Name']: item['Value']
                for item in stk_callback.get('CallbackMetadata', {}).get('Item', [])
                if 'Name' in item
            }
            transaction.mpesa_receipt_number = metadata.get('MpesaReceiptNumber', '')
            transaction.status = MpesaTransaction.Status.SUCCESS
            transaction.completed_at = timezone.now()
            transaction.save()

            order = transaction.order
            if order and order.payment_status == Order.PaymentStatus.PENDING:
                order.payment_method = Order.PaymentMethod.MPESA
                order.mark_as_paid()
                Payment.objects.update_or_create(
                    order=order,
                    defaults={
                        'provider': 'mpesa',
                        'provider_payment_id': (
                            transaction.mpesa_receipt_number or transaction.checkout_request_id
                        ),
                        'amount': order.total,
                        'currency': 'KES',
                        'status': Payment.Status.COMPLETED,
                        'provider_response': payload,
                        'completed_at': timezone.now(),
                    }
                )

            return Response({'ResultCode': 0, 'ResultDesc': 'Accepted'})

        transaction.status = MpesaTransaction.Status.FAILED
        transaction.save()

        order = transaction.order
        if order and order.payment_status == Order.PaymentStatus.PENDING:
            order.payment_status = Order.PaymentStatus.FAILED
            order.save(update_fields=['payment_status'])

        return Response({'ResultCode': 0, 'ResultDesc': 'Accepted'})


class MpesaSTKPushView(APIView):
    """
    POST /payments/mpesa/stkpush/

    Initiate an M-Pesa STK push from the backend.
    Expects JSON body: { "phone": "254712345678", "amount": 100 }
    Returns the initiated transaction ID and the raw Daraja response.

    NOTE: This endpoint is open (no auth) to make ngrok/M-Pesa sandbox testing
    easy. In production, add an appropriate permission class.
    """
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        phone = request.data.get('phone')
        amount = request.data.get('amount')

        if not phone:
            raise ValidationError({'phone': 'This field is required.'})
        if amount is None:
            raise ValidationError({'amount': 'This field is required.'})

        try:
            phone = MpesaGateway._normalize_phone(phone)
        except Exception as exc:
            raise ValidationError({'phone': f'Invalid phone number: {exc}'}) from exc

        try:
            amount = Decimal(str(amount))
        except Exception as exc:
            raise ValidationError({'amount': f'Invalid amount: {exc}'}) from exc

        if amount <= 0:
            raise ValidationError({'amount': 'Amount must be greater than zero.'})

        transaction = MpesaTransaction.objects.create(
            phone_number=phone,
            amount=amount,
            transaction_desc='STK push payment',
            status=MpesaTransaction.Status.PENDING,
            raw_request={
                'phone': phone,
                'amount': str(amount),
                'callback_url': settings.MPESA_CALLBACK_URL,
            },
        )
        transaction.account_reference = f"GP-{transaction.id}"[:20]
        transaction.save(update_fields=['account_reference'])

        try:
            gateway = MpesaGateway()
            response = gateway.initiate_stk_push(
                phone_number=phone,
                amount=amount,
                account_reference=transaction.account_reference,
                transaction_desc=transaction.transaction_desc,
            )

            transaction.raw_response = response
            transaction.status = MpesaTransaction.Status.INITIATED
            transaction.merchant_request_id = response.get('MerchantRequestID', '')
            transaction.checkout_request_id = response.get('CheckoutRequestID', '')
            transaction.result_desc = response.get('ResponseDescription', '')
            transaction.save()

            return Response(
                {
                    'transaction_id': transaction.id,
                    'checkout_request_id': transaction.checkout_request_id,
                    'merchant_request_id': transaction.merchant_request_id,
                    'status': transaction.status,
                    'daraja_response': response,
                },
                status=status.HTTP_200_OK,
            )
        except MpesaError as exc:
            transaction.status = MpesaTransaction.Status.FAILED
            transaction.result_desc = str(exc)
            transaction.save()
            return Response(
                {'error': str(exc), 'transaction_id': transaction.id},
                status=status.HTTP_502_BAD_GATEWAY,
            )


class TransactionSearchView(APIView):
    """
    GET /payments/transactions/search/ - Backend unified transaction search.

    Aggregates wallet transactions, points transactions, M-Pesa transactions,
    and order payment records into a single searchable list for admins.

    Query parameters:
      q            - free-text search across user email, order number, references, etc.
      type         - filter by transaction category: wallet, points, mpesa, payment
      status       - filter by status (applied to M-Pesa / payment records)
      user_email   - filter by user email
      from         - start date (YYYY-MM-DD)
      to           - end date (YYYY-MM-DD)
      page         - page number (default 1)
      page_size    - items per page (default 20, max 100)
    """
    permission_classes = [permissions.IsAuthenticated, IsPlatformAdmin]
    default_page_size = 20
    max_page_size = 100

    def _parse_date(self, value):
        if not value:
            return None
        try:
            return datetime.strptime(value, '%Y-%m-%d').date()
        except ValueError:
            raise ValidationError({'date': 'Use YYYY-MM-DD format.'})

    def _apply_date_filter(self, queryset, from_date, to_date):
        if from_date:
            queryset = queryset.filter(created_at__date__gte=from_date)
        if to_date:
            queryset = queryset.filter(created_at__date__lte=to_date)
        return queryset

    def _apply_user_email_filter(self, queryset, user_email, email_field):
        if not user_email:
            return queryset
        return queryset.filter(**{f'{email_field}__iexact': user_email})

    def _build_q_filter(self, model_fields, q):
        if not q:
            return Q()
        query = Q()
        for field in model_fields:
            query |= Q(**{f'{field}__icontains': q})
        return query

    def _serialize_wallet(self, obj):
        return {
            'id': obj.id,
            'type': 'wallet',
            'subtype': obj.transaction_type,
            'user_email': obj.wallet.user.email if obj.wallet and obj.wallet.user else '',
            'amount': obj.amount,
            'currency': 'KES',
            'status': 'completed',
            'reference': obj.order_reference or '',
            'description': obj.description or '',
            'created_at': obj.created_at,
            'details': {
                'wallet_id': obj.wallet_id,
                'transaction_type': obj.transaction_type,
            },
        }

    def _serialize_points(self, obj):
        return {
            'id': obj.id,
            'type': 'points',
            'subtype': obj.transaction_type,
            'user_email': obj.user.email if obj.user else '',
            'amount': obj.points,
            'currency': 'PTS',
            'status': 'completed',
            'reference': obj.order_reference or '',
            'description': obj.description or '',
            'created_at': obj.created_at,
            'details': {
                'user_id': obj.user_id,
                'transaction_type': obj.transaction_type,
            },
        }

    def _serialize_mpesa(self, obj):
        return {
            'id': obj.id,
            'type': 'mpesa',
            'subtype': '',
            'user_email': obj.order.user.email if obj.order and obj.order.user else (obj.order.guest_email if obj.order else ''),
            'amount': obj.amount,
            'currency': 'KES',
            'status': obj.status,
            'reference': obj.mpesa_receipt_number or obj.checkout_request_id or '',
            'description': obj.transaction_desc or '',
            'created_at': obj.created_at,
            'details': {
                'phone_number': obj.phone_number,
                'checkout_request_id': obj.checkout_request_id,
                'merchant_request_id': obj.merchant_request_id,
                'mpesa_receipt_number': obj.mpesa_receipt_number,
                'order_number': obj.order.order_number if obj.order else None,
            },
        }

    def _serialize_payment(self, obj):
        return {
            'id': obj.id,
            'type': 'payment',
            'subtype': obj.provider,
            'user_email': obj.order.user.email if obj.order and obj.order.user else (obj.order.guest_email if obj.order else ''),
            'amount': obj.amount,
            'currency': obj.currency,
            'status': obj.status,
            'reference': obj.provider_payment_id or '',
            'description': obj.provider or '',
            'created_at': obj.created_at,
            'details': {
                'provider': obj.provider,
                'order_number': obj.order.order_number if obj.order else None,
            },
        }

    def get(self, request):
        q = request.query_params.get('q', '').strip()
        transaction_type = request.query_params.get('type', '').strip().lower()
        status_filter = request.query_params.get('status', '').strip().lower()
        user_email = request.query_params.get('user_email', '').strip()
        from_date = self._parse_date(request.query_params.get('from'))
        to_date = self._parse_date(request.query_params.get('to'))

        page = int(request.query_params.get('page', 1))
        page_size = min(
            int(request.query_params.get('page_size', self.default_page_size)),
            self.max_page_size,
        )

        results = []

        # Wallet transactions
        if not transaction_type or transaction_type == 'wallet':
            wallet_qs = WalletTransaction.objects.select_related('wallet__user')
            wallet_qs = self._apply_date_filter(wallet_qs, from_date, to_date)
            wallet_qs = self._apply_user_email_filter(wallet_qs, user_email, 'wallet__user__email')
            if q:
                wallet_qs = wallet_qs.filter(
                    self._build_q_filter(
                        ['wallet__user__email', 'wallet__user__username', 'order_reference', 'description'],
                        q,
                    )
                )
            results.extend(self._serialize_wallet(obj) for obj in wallet_qs)

        # Points transactions
        if not transaction_type or transaction_type == 'points':
            points_qs = PointsTransaction.objects.select_related('user')
            points_qs = self._apply_date_filter(points_qs, from_date, to_date)
            points_qs = self._apply_user_email_filter(points_qs, user_email, 'user__email')
            if q:
                points_qs = points_qs.filter(
                    self._build_q_filter(
                        ['user__email', 'user__username', 'order_reference', 'description'],
                        q,
                    )
                )
            results.extend(self._serialize_points(obj) for obj in points_qs)

        # M-Pesa transactions
        if not transaction_type or transaction_type == 'mpesa':
            mpesa_qs = MpesaTransaction.objects.select_related('order', 'order__user')
            mpesa_qs = self._apply_date_filter(mpesa_qs, from_date, to_date)
            mpesa_qs = self._apply_user_email_filter(mpesa_qs, user_email, 'order__user__email')
            if status_filter:
                mpesa_qs = mpesa_qs.filter(status=status_filter)
            if q:
                mpesa_qs = mpesa_qs.filter(
                    self._build_q_filter(
                        [
                            'phone_number', 'mpesa_receipt_number', 'checkout_request_id',
                            'merchant_request_id', 'order__order_number',
                            'order__user__email', 'order__guest_email', 'transaction_desc',
                        ],
                        q,
                    )
                )
            results.extend(self._serialize_mpesa(obj) for obj in mpesa_qs)

        # Order payments
        if not transaction_type or transaction_type == 'payment':
            payment_qs = Payment.objects.select_related('order', 'order__user')
            payment_qs = self._apply_date_filter(payment_qs, from_date, to_date)
            payment_qs = self._apply_user_email_filter(payment_qs, user_email, 'order__user__email')
            if status_filter:
                payment_qs = payment_qs.filter(status=status_filter)
            if q:
                payment_qs = payment_qs.filter(
                    self._build_q_filter(
                        [
                            'provider', 'provider_payment_id', 'order__order_number',
                            'order__user__email', 'order__guest_email',
                        ],
                        q,
                    )
                )
            results.extend(self._serialize_payment(obj) for obj in payment_qs)

        # Sort by created_at descending
        results.sort(key=lambda x: x['created_at'], reverse=True)

        paginator = Paginator(results, page_size)
        page_obj = paginator.get_page(page)

        serializer = UnifiedTransactionSerializer(page_obj.object_list, many=True)

        return Response({
            'count': paginator.count,
            'next': page_obj.next_page_number() if page_obj.has_next() else None,
            'previous': page_obj.previous_page_number() if page_obj.has_previous() else None,
            'results': serializer.data,
        })
