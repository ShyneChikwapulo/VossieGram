from django.urls import path

from . import views

urlpatterns = [
    path('', views.home, name='index'),
    path('news/<int:pk>/', views.discussion, name='article'),
    path('news/<int:pk>/comments', views.comment, name='article-comment'),
    path('news/comments/<int:pk>/delete', views.comment_delete, name='comment-delete'),
    path('news/comments/<int:pk>/report', views.comment_report, name='comment-report'),
    path('news/<int:pk>/report', views.article_report, name='article-report'),
    path('news/<int:pk>/vote', views.vote, name='article-vote'),
    path('news/<int:pk>/save', views.save, name='article-save'),
    path('saved/', views.saved, name='saved'),
    path('moderation/', views.moderation_queue, name='moderation'),
    path('moderation/log/', views.moderation_log, name='moderation-log'),
    path('moderation/<str:kind>/<int:pk>/restore', views.moderation_restore, name='moderation-restore'),
    path('moderation/<str:kind>/<int:pk>/hide', views.moderation_hide, name='moderation-hide'),
    path('moderation/<str:kind>/<int:pk>/dismiss', views.moderation_dismiss, name='moderation-dismiss'),
]
