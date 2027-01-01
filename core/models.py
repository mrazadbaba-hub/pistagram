from django.conf import settings
from django.db import models

class Profile(models.Model):
    user=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='profile')
    bio=models.CharField(max_length=160,blank=True)
    avatar=models.CharField(max_length=500,blank=True)
    is_private=models.BooleanField(default=False)

class Follow(models.Model):
    follower=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='following_links')
    following=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='follower_links')
    created=models.FloatField(default=0)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['follower','following'],name='unique_follow_relation')]

class Post(models.Model):
    author=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='posts')
    media=models.CharField(max_length=500)
    kind=models.CharField(max_length=12,default='image')
    caption=models.CharField(max_length=2200,blank=True)
    created=models.FloatField()
    story=models.BooleanField(default=False)
    music=models.CharField(max_length=500,blank=True)

class Like(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    post=models.ForeignKey(Post,on_delete=models.CASCADE,related_name='likes')
    class Meta:
        constraints=[models.UniqueConstraint(fields=['user','post'],name='unique_post_like')]

class Comment(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    post=models.ForeignKey(Post,on_delete=models.CASCADE,related_name='comments')
    body=models.CharField(max_length=1000)
    created=models.FloatField()

class Message(models.Model):
    sender=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='sent_messages')
    receiver=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='received_messages')
    body=models.CharField(max_length=2000)
    created=models.FloatField()
    seen=models.BooleanField(default=False)

class Notification(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='notifications')
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='actions')
    body=models.CharField(max_length=200)
    created=models.FloatField()
    seen=models.BooleanField(default=False)

class Presence(models.Model):
    user=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    last_seen=models.FloatField()
