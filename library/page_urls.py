from django.urls import path

from . import views

urlpatterns = [
    path('', views.library, name='library'),
    path('<str:provider>/<str:external_id>', views.book, name='library_book'),
]
