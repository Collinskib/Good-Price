from django.urls import path
from .views import (
    WalletDetailView,
    WalletTransactionsView,
    PointsTransactionsView,
    DepositView,
    RedeemPointsView,
    MpesaCallbackView,
    MpesaSTKPushView,
    TransactionSearchView,
)

app_name = 'payments'

urlpatterns = [
    path('wallet/', WalletDetailView.as_view(), name='wallet-detail'),
    path('wallet/deposit/', DepositView.as_view(), name='wallet-deposit'),
    path('wallet/transactions/', WalletTransactionsView.as_view(), name='wallet-transactions'),
    path('wallet/redeem-points/', RedeemPointsView.as_view(), name='wallet-redeem-points'),
    path('points/transactions/', PointsTransactionsView.as_view(), name='points-transactions'),
    path('mpesa/callback/', MpesaCallbackView.as_view(), name='mpesa-callback'),
    path('mpesa/stkpush/', MpesaSTKPushView.as_view(), name='mpesa-stkpush'),
    path('transactions/search/', TransactionSearchView.as_view(), name='transaction-search'),
]
