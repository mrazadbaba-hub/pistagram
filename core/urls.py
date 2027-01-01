from django.urls import path
from . import views
urlpatterns=[
 path('state',views.state),path('register',views.register),path('login',views.login_view),path('logout',views.logout_view),
 path('post',views.create_post),path('profile',views.update_profile),path('like',views.toggle_like),path('comment',views.create_comment),
 path('comments',views.comments),path('follow',views.toggle_follow),path('message',views.send_message),path('messages',views.messages),
 path('inbox',views.inbox),path('seen',views.mark_seen),path('delete',views.delete_post),
]
