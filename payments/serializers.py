from decimal import Decimal
from rest_framework import serializers
from .models import Wallet, WalletTransaction, PointsTransaction


class WalletSerializer(serializers.ModelSerializer):
    """Serializer for wallet balance and points."""
    
    class Meta:
        model = Wallet
        fields = ['id', 'balance', 'points', 'created_at', 'updated_at']
        read_only_fields = fields


class WalletTransactionSerializer(serializers.ModelSerializer):
    """Serializer for wallet transaction history."""
    
    class Meta:
        model = WalletTransaction
        fields = [
            'id', 'amount', 'transaction_type', 'description',
            'order_reference', 'created_at'
        ]
        read_only_fields = fields


class PointsTransactionSerializer(serializers.ModelSerializer):
    """Serializer for points transaction history."""
    
    class Meta:
        model = PointsTransaction
        fields = [
            'id', 'points', 'transaction_type', 'description',
            'order_reference', 'created_at'
        ]
        read_only_fields = fields


class DepositSerializer(serializers.Serializer):
    """Serializer for depositing funds into a wallet."""
    amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal('0.01')
    )
    description = serializers.CharField(
        max_length=255,
        required=False,
        default='Wallet deposit'
    )


class RedeemPointsSerializer(serializers.Serializer):
    """Serializer for redeeming points into wallet credit."""
    points = serializers.IntegerField(min_value=1)


class UnifiedTransactionSerializer(serializers.Serializer):
    """Serializer for the cross-model transaction search endpoint."""
    id = serializers.IntegerField()
    type = serializers.CharField()
    subtype = serializers.CharField(allow_blank=True)
    user_email = serializers.CharField(allow_blank=True)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    currency = serializers.CharField()
    status = serializers.CharField(allow_blank=True)
    reference = serializers.CharField(allow_blank=True)
    description = serializers.CharField(allow_blank=True)
    created_at = serializers.DateTimeField()
    details = serializers.DictField()
