from django.urls import path

from . import views

urlpatterns = [
    path('search', views.search, name='books_api_search'),
    path('<str:provider>/<str:external_id>', views.book_detail, name='books_api_detail'),
]
