from django.urls import path

from . import views

urlpatterns = [
    path('', views.home, name='index'),
    path('news/<int:pk>/vote', views.vote, name='article-vote'),
]
