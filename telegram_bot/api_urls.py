from django.urls import path

from . import api

app_name = 'app_auth'
urlpatterns = [
    path('redeem', api.redeem, name='redeem'),
    path('status', api.status, name='status'),
    path('logout', api.logout, name='logout'),
]
