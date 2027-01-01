import os
import cloudinary
import cloudinary.uploader
import base64,binascii,re,secrets,time,json
from pathlib import Path
from django.conf import settings
from django.contrib.auth import authenticate,login,logout
from django.contrib.auth.models import User
from django.db import IntegrityError,transaction
from django.db.models import Count,Q
from django.http import JsonResponse
from django.views.decorators.http import require_GET,require_POST
from django.views.decorators.csrf import csrf_exempt
from .models import Profile,Follow,Post,Like,Comment,Message,Notification,Presence

TYPES={'data:image/jpeg;base64':('.jpg','image'),'data:image/png;base64':('.png','image'),'data:image/webp;base64':('.webp','image'),'data:video/mp4;base64':('.mp4','video'),'data:video/webm;base64':('.webm','video'),'data:audio/mpeg;base64':('.mp3','audio'),'data:audio/mp3;base64':('.mp3','audio'),'data:audio/wav;base64':('.wav','audio'),'data:audio/ogg;base64':('.ogg','audio'),'data:audio/mp4;base64':('.m4a','audio')}
def data(request):
 try:return json.loads(request.body or b'{}')
 except (ValueError,UnicodeDecodeError):return {}
def err(msg,status=400):return JsonResponse({'error':str(msg)},status=status)
def auth_user(request):return request.user if request.user.is_authenticated else None
def need_user(request):
 u=auth_user(request)
 return (u,None) if u else (None,err('Please log in first.',401))
def profile(u):return Profile.objects.get_or_create(user=u)[0]
def public(u):
 p=profile(u);return {'id':u.id,'username':u.username,'bio':p.bio,'avatar':p.avatar}
def notify(target,actor,body):
 if target.id!=actor.id:Notification.objects.create(user=target,actor=actor,body=body,created=time.time())
def save_media(value):
    if not isinstance(value, str) or ',' not in value:
        raise ValueError('Select a photo or video.')

    head, b64 = value.split(',', 1)

    if head not in TYPES:
        raise ValueError('Use JPG, PNG, WebP, MP4 or WebM.')

    try:
        raw = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError('Invalid media file.')

    if not raw or len(raw) > 3 * 1024 * 1024:
        raise ValueError('Media must be under 3 MB.')

    cloudinary.config(
        cloud_name=os.environ.get('CLOUDINARY_CLOUD_NAME'),
        api_key=os.environ.get('CLOUDINARY_API_KEY'),
        api_secret=os.environ.get('CLOUDINARY_API_SECRET'),
        secure=True
    )

    if not all([
        os.environ.get('CLOUDINARY_CLOUD_NAME'),
        os.environ.get('CLOUDINARY_API_KEY'),
        os.environ.get('CLOUDINARY_API_SECRET')
    ]):
        raise ValueError('Cloudinary credentials are not configured.')

    ext, kind = TYPES[head]
    resource_type = 'image' if kind == 'image' else 'video'

    try:
        result = cloudinary.uploader.upload(
            value,
            resource_type=resource_type
        )
        return result['secure_url'], kind
    except Exception:
        raise ValueError('Cloudinary upload failed. Please try again.')

@csrf_exempt
@require_POST
def register(request):
 d=data(request);name=str(d.get('username','')).strip();email=str(d.get('email','')).strip().lower();pw=str(d.get('password',''))
 if not re.fullmatch(r'[A-Za-z0-9_.]{3,24}',name):return err('Username: 3–24 letters, numbers, dots or underscores.')
 if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):return err('Enter a valid email.')
 if len(pw)<8:return err('Password needs at least 8 characters.')
 try:
  with transaction.atomic():u=User.objects.create_user(username=name,email=email,password=pw);Profile.objects.create(user=u)
 except IntegrityError:return err('Username or email already exists.')
 login(request,u);return JsonResponse({'ok':True})

@csrf_exempt
@require_POST
def login_view(request):
 d=data(request);u0=User.objects.filter(email__iexact=str(d.get('email','')).strip()).first();u=authenticate(request,username=u0.username,password=str(d.get('password',''))) if u0 else None
 if not u:return err('Incorrect email or password.')
 login(request,u);return JsonResponse({'ok':True})

@csrf_exempt
@require_POST
def logout_view(request):logout(request);return JsonResponse({'ok':True})

@require_GET
def state(request):
 uid=request.user.id if request.user.is_authenticated else None;now=time.time()
 if uid:Presence.objects.update_or_create(user_id=uid,defaults={'last_seen':now})
 users=[]
 for u in User.objects.all().order_by('id'):
  pr=Presence.objects.filter(user=u).first();last=pr.last_seen if pr else 0
  users.append({**public(u),'last_seen':last,'active':int(last>now-90),'has_story':Post.objects.filter(author=u,story=True,created__gt=now-86400).exists()})
 liked=set(Like.objects.filter(user_id=uid).values_list('post_id',flat=True)) if uid else set();posts=[]
 for p in Post.objects.select_related('author').annotate(like_count=Count('likes')).order_by('-created'):
  posts.append({'id':p.id,'uid':p.author_id,'media':p.media,'kind':p.kind,'caption':p.caption,'created':p.created,'story':int(p.story),'music':p.music,'username':p.author.username,'avatar':profile(p.author).avatar,'likes':p.like_count,'liked':p.id in liked})
 following=list(Follow.objects.filter(follower_id=uid).values_list('following_id',flat=True)) if uid else [];followers=list(Follow.objects.filter(following_id=uid).values_list('follower_id',flat=True)) if uid else []
 me=None;notices=[];unread=0;reels=[]
 if uid:
  me={**public(request.user),'email':request.user.email,'posts_count':Post.objects.filter(author_id=uid,story=False).count(),'followers_count':len(followers),'following_count':len(following)}
  notices=[{'id':n.id,'uid':n.user_id,'actor':n.actor_id,'body':n.body,'created':n.created,'seen':n.seen,'username':n.actor.username} for n in Notification.objects.filter(user_id=uid).select_related('actor').order_by('-id')[:50]]
  unread=Message.objects.filter(receiver_id=uid,seen=False).count()
  for p in Post.objects.filter(kind='video',story=False,likes__user__following_links__follower_id=uid).distinct().select_related('author').annotate(like_count=Count('likes')).order_by('-created')[:50]:
   reels.append({'id':p.id,'uid':p.author_id,'media':p.media,'kind':p.kind,'caption':p.caption,'created':p.created,'story':0,'music':p.music,'username':p.author.username,'avatar':profile(p.author).avatar,'likes':p.like_count,'liked':Like.objects.filter(user_id=uid,post=p).exists(),'liked_by':''})
 return JsonResponse({'me':me,'users':users,'posts':posts,'following':following,'followers':followers,'notifications':notices,'unread_messages':unread,'friend_reels':reels})

@csrf_exempt
@require_POST
def create_post(request):
 u,r=need_user(request)
 if r:return r
 d=data(request)
 try:
  media,kind=save_media(d.get('media'));music=''
  if d.get('music'):
   if not d.get('story'):return err('Music can be added to stories only.')
   music,mk=save_media(d['music'])
   if mk!='audio':return err('Choose an audio file for story music.')
  Post.objects.create(author=u,media=media,kind=kind,caption=str(d.get('caption',''))[:2200],created=time.time(),story=bool(d.get('story')),music=music)
  return JsonResponse({'ok':True})
 except ValueError as e:return err(e)

@csrf_exempt
@require_POST
def update_profile(request):
 u,r=need_user(request)
 if r:return r
 d=data(request);p=profile(u);p.bio=str(d.get('bio',''))[:160]
 if d.get('avatar'):
  try:url,kind=save_media(d['avatar'])
  except ValueError as e:return err(e)
  if kind!='image':return err('Choose an image for your profile.')
  p.avatar=url
 p.save();return JsonResponse({'ok':True})

@csrf_exempt
@require_POST
def toggle_like(request):
 u,r=need_user(request)
 if r:return r
 p=Post.objects.filter(pk=data(request).get('id')).first()
 if not p:return err('Post not found.')
 obj=Like.objects.filter(user=u,post=p).first()
 if obj:obj.delete();return JsonResponse({'status':'unliked'})
 Like.objects.create(user=u,post=p);notify(p.author,u,'liked your post');return JsonResponse({'status':'liked'})

@csrf_exempt
@require_POST
def create_comment(request):
 u,r=need_user(request)
 if r:return r
 d=data(request);p=Post.objects.filter(pk=d.get('id')).first();body=str(d.get('body','')).strip()[:1000]
 if not p:return err('Post not found.')
 if not body:return err('Write a comment.')
 Comment.objects.create(user=u,post=p,body=body,created=time.time());notify(p.author,u,'replied to your story' if p.story else 'commented on your post');return JsonResponse({'ok':True})

@require_GET
def comments(request):
 u,r=need_user(request)
 if r:return r
 rows=[{'id':c.id,'uid':c.user_id,'pid':c.post_id,'body':c.body,'created':c.created,'username':c.user.username} for c in Comment.objects.filter(post_id=request.GET.get('id','0')).select_related('user').order_by('id')]
 return JsonResponse(rows,safe=False)

@csrf_exempt
@require_POST
def toggle_follow(request):
 u,r=need_user(request)
 if r:return r
 target=User.objects.filter(pk=data(request).get('user')).first()
 if not target or target==u:return err('Invalid user.')
 rel=Follow.objects.filter(follower=u,following=target).first()
 if rel:rel.delete();return JsonResponse({'status':'unfollowed'})
 back=Follow.objects.filter(follower=target,following=u).exists();Follow.objects.create(follower=u,following=target,created=time.time());notify(target,u,'followed you back' if back else 'started following you');return JsonResponse({'status':'followed'})

@require_GET
def inbox(request):
 u,r=need_user(request)
 if r:return r
 now=time.time();people=[]
 for other in User.objects.exclude(pk=u.pk):
  pr=Presence.objects.filter(user=other).first();last=pr.last_seen if pr else 0
  conv=Message.objects.filter(Q(sender=u,receiver=other)|Q(sender=other,receiver=u)).order_by('-created','-id');m=conv.first();s=Post.objects.filter(author=other,story=True,created__gt=now-86400).order_by('-created').first()
  people.append({'id':other.id,'username':other.username,'avatar':profile(other).avatar,'bio':profile(other).bio,'last_seen':last,'active':int(last>now-90),'has_story':bool(s),'story_media':s.media if s else None,'story_created':s.created if s else None,'last_message':m.body if m else None,'last_created':m.created if m else None,'last_sender':m.sender_id if m else None,'unread':Message.objects.filter(sender=other,receiver=u,seen=False).count()})
 people.sort(key=lambda x:(x['last_created'] or 0,x['username'].lower()),reverse=True);return JsonResponse(people,safe=False)

@require_GET
def messages(request):
 u,r=need_user(request)
 if r:return r
 try:target=int(request.GET.get('user','0'))
 except ValueError:return err('Invalid user.')
 Message.objects.filter(sender_id=target,receiver=u,seen=False).update(seen=True);Notification.objects.filter(user=u,actor_id=target,body='sent you a message',seen=False).update(seen=True)
 qs=Message.objects.filter(Q(sender=u,receiver_id=target)|Q(sender_id=target,receiver=u)).order_by('id')
 return JsonResponse([{'id':m.id,'uid':m.sender_id,'target':m.receiver_id,'body':m.body,'created':m.created,'seen':m.seen} for m in qs],safe=False)

@csrf_exempt
@require_POST
def send_message(request):
 u,r=need_user(request)
 if r:return r
 d=data(request);target=User.objects.filter(pk=d.get('user')).first();body=str(d.get('body','')).strip()[:2000]
 if not target or not body:return err('Choose a user and write a message.')
 Message.objects.create(sender=u,receiver=target,body=body,created=time.time());notify(target,u,'sent you a message');return JsonResponse({'ok':True})

@csrf_exempt
@require_POST
def mark_seen(request):
 u,r=need_user(request)
 if r:return r
 Notification.objects.filter(user=u,seen=False).update(seen=True);return JsonResponse({'ok':True})

@csrf_exempt
@require_POST
def delete_post(request):
 u,r=need_user(request)
 if r:return r
 Post.objects.filter(pk=data(request).get('id'),author=u).delete();return JsonResponse({'ok':True})
