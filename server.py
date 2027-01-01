from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
import sqlite3, json, hashlib, hmac, secrets, base64, time, re, mimetypes
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs
ROOT=Path(__file__).resolve().parent
DB=ROOT/'pistagram.db'
UPLOAD=ROOT/'uploads'; UPLOAD.mkdir(exist_ok=True)
def db():
    c=sqlite3.connect(DB,timeout=15); c.row_factory=sqlite3.Row; return c
def rows(c,sql,args=()): return [dict(x) for x in c.execute(sql,args)]
def init():
    with db() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE COLLATE NOCASE,email TEXT UNIQUE COLLATE NOCASE,pass TEXT,bio TEXT DEFAULT '',avatar TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,uid INTEGER,expires REAL);
        CREATE TABLE IF NOT EXISTS posts(id INTEGER PRIMARY KEY,uid INTEGER,media TEXT,kind TEXT,caption TEXT,created REAL,story INTEGER DEFAULT 0,music TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS likes(uid INTEGER,pid INTEGER,PRIMARY KEY(uid,pid));
        CREATE TABLE IF NOT EXISTS follows(uid INTEGER,target INTEGER,PRIMARY KEY(uid,target));
        CREATE TABLE IF NOT EXISTS comments(id INTEGER PRIMARY KEY,uid INTEGER,pid INTEGER,body TEXT,created REAL);
        CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY,uid INTEGER,target INTEGER,body TEXT,created REAL,seen INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY,uid INTEGER,actor INTEGER,body TEXT,created REAL,seen INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS presence(uid INTEGER PRIMARY KEY,last_seen REAL NOT NULL);
        ''')
        # Upgrade databases created by earlier Pistagram versions.
        post_cols={r['name'] for r in c.execute('PRAGMA table_info(posts)')}
        if 'music' not in post_cols: c.execute("ALTER TABLE posts ADD COLUMN music TEXT DEFAULT ''")
        cols={r['name'] for r in c.execute('PRAGMA table_info(messages)')}
        if 'seen' not in cols: c.execute('ALTER TABLE messages ADD COLUMN seen INTEGER DEFAULT 0')
        if not c.execute('SELECT 1 FROM users LIMIT 1').fetchone():
            samples=[('pistagram.studio','Pistagram Studio','https://images.unsplash.com/photo-1470770841072-f978cf4d019e?w=1100&q=85'),('city.frames','City Frames','https://images.unsplash.com/photo-1519608487953-e999c86e7455?w=1100&q=85'),('nature.diary','Nature Diary','https://images.unsplash.com/photo-1441974231531-c6227db76b6e?w=1100&q=85')]
            for i,(name,bio,url) in enumerate(samples):
                uid=c.execute('INSERT INTO users(username,bio) VALUES(?,?)',(name,bio)).lastrowid
                c.execute('INSERT INTO posts(uid,media,kind,caption,created) VALUES(?,?,?,?,?)',(uid,url,'image',['A quiet moment in the mountains.','City lights after dark.','A walk through the forest.'][i],time.time()-i*3600))
def hashpass(p,s=None):
    s=s or secrets.token_hex(16); return s+':'+hashlib.pbkdf2_hmac('sha256',p.encode(),s.encode(),200000).hex()
def public(c,uid):
    x=c.execute('SELECT id,username,bio,avatar FROM users WHERE id=?',(uid,)).fetchone(); return dict(x) if x else None
def notify(c,uid,actor,body):
    if uid!=actor: c.execute('INSERT INTO notifications(uid,actor,body,created) VALUES(?,?,?,?)',(uid,actor,body,time.time()))
def media(data):
    if not isinstance(data,str) or ',' not in data: raise ValueError('Select a photo or video.')
    head,b64=data.split(',',1); types={'data:image/jpeg;base64':'.jpg','data:image/png;base64':'.png','data:image/webp;base64':'.webp','data:video/mp4;base64':'.mp4','data:video/webm;base64':'.webm','data:audio/mpeg;base64':'.mp3','data:audio/mp3;base64':'.mp3','data:audio/wav;base64':'.wav','data:audio/ogg;base64':'.ogg','data:audio/mp4;base64':'.m4a'}
    if head not in types: raise ValueError('Use JPG, PNG, WebP, MP4 or WebM.')
    raw=base64.b64decode(b64,validate=True)
    if not raw or len(raw)>15*1024*1024: raise ValueError('Media must be under 15 MB.')
    name=secrets.token_hex(16)+types[head]; (UPLOAD/name).write_bytes(raw); return '/uploads/'+name, 'video' if types[head] in ('.mp4','.webm') else ('audio' if types[head] in ('.mp3','.wav','.ogg','.m4a') else 'image')
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw): super().__init__(*a,directory=str(ROOT/'static'),**kw)
    def reply(self,obj,status=200,cookie=None):
        b=json.dumps(obj).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(b))); self.send_header('Cache-Control','no-store')
        if cookie: self.send_header('Set-Cookie',cookie)
        self.end_headers(); self.wfile.write(b)
    def uid(self,c):
        try:
            co=SimpleCookie(self.headers.get('Cookie','')); token=co['pistagram'].value
            r=c.execute('SELECT uid FROM sessions WHERE token=? AND expires>?',(token,time.time())).fetchone(); return r['uid'] if r else None
        except: return None
    def do_GET(self):
        path=urlparse(self.path).path; q=parse_qs(urlparse(self.path).query)
        if path.startswith('/uploads/'):
            name=path.split('/')[-1]
            if not re.fullmatch(r'[a-f0-9]{32}\.(jpg|png|webp|mp4|webm|mp3|wav|ogg|m4a)',name): self.send_error(404); return
            f=UPLOAD/name
            if not f.is_file(): self.send_error(404); return
            data=f.read_bytes(); self.send_response(200); self.send_header('Content-Type',mimetypes.guess_type(str(f))[0] or 'application/octet-stream'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data); return
        if not path.startswith('/api/'): return super().do_GET()
        with db() as c:
            uid=self.uid(c)
            if path=='/api/state':
                if uid: c.execute('INSERT INTO presence(uid,last_seen) VALUES(?,?) ON CONFLICT(uid) DO UPDATE SET last_seen=excluded.last_seen',(uid,time.time())); c.commit()
                users=rows(c,'''SELECT u.id,u.username,u.bio,u.avatar,COALESCE(pr.last_seen,0) AS last_seen,
                    CASE WHEN COALESCE(pr.last_seen,0)>? THEN 1 ELSE 0 END AS active,
                    EXISTS(SELECT 1 FROM posts sp WHERE sp.uid=u.id AND sp.story=1 AND sp.created>?) AS has_story
                    FROM users u LEFT JOIN presence pr ON pr.uid=u.id ORDER BY u.id''',(time.time()-90,time.time()-86400))
                posts=rows(c,'''SELECT p.*,u.username,u.avatar,(SELECT COUNT(*) FROM likes l WHERE l.pid=p.id) AS likes FROM posts p JOIN users u ON u.id=p.uid ORDER BY p.created DESC''')
                liked={r['pid'] for r in c.execute('SELECT pid FROM likes WHERE uid=?',(uid,))}; following=[r['target'] for r in c.execute('SELECT target FROM follows WHERE uid=?',(uid,))]; followers=[r['uid'] for r in c.execute('SELECT uid FROM follows WHERE target=?',(uid,))] if uid else []
                for p in posts: p['liked']=p['id'] in liked
                notifications=rows(c,'SELECT n.*,u.username FROM notifications n JOIN users u ON u.id=n.actor WHERE n.uid=? ORDER BY n.id DESC LIMIT 50',(uid,)) if uid else []
                unread_messages=c.execute('SELECT COUNT(*) FROM messages WHERE target=? AND seen=0',(uid,)).fetchone()[0] if uid else 0
                friend_reels=rows(c,'''SELECT p.*,u.username,u.avatar,COUNT(l.uid) AS likes, GROUP_CONCAT(f.username, ', ') AS liked_by
                    FROM posts p JOIN users u ON u.id=p.uid JOIN likes l ON l.pid=p.id
                    JOIN users f ON f.id=l.uid JOIN follows rel ON rel.uid=? AND rel.target=l.uid
                    WHERE p.kind='video' AND p.story=0 GROUP BY p.id ORDER BY p.created DESC LIMIT 50''',(uid,)) if uid else []
                for p in friend_reels: p['liked']=bool(c.execute('SELECT 1 FROM likes WHERE uid=? AND pid=?',(uid,p['id'])).fetchone())
                me=public(c,uid) if uid else None
                if me: me['email']=c.execute('SELECT email FROM users WHERE id=?',(uid,)).fetchone()['email']
                self.reply(dict(me=me,users=users,posts=posts,following=following,followers=followers,notifications=notifications,unread_messages=unread_messages,friend_reels=friend_reels)); return
            if not uid: self.reply({'error':'Please log in first.'},401); return
            if path=='/api/inbox':
                people=rows(c,'''SELECT u.id,u.username,u.avatar,u.bio,COALESCE(pr.last_seen,0) AS last_seen,
                    CASE WHEN COALESCE(pr.last_seen,0)>? THEN 1 ELSE 0 END AS active,
                    EXISTS(SELECT 1 FROM posts sp WHERE sp.uid=u.id AND sp.story=1 AND sp.created>?) AS has_story,
                    (SELECT p.media FROM posts p WHERE p.uid=u.id AND p.story=1 AND p.created>? ORDER BY p.created DESC LIMIT 1) AS story_media,
                    (SELECT p.created FROM posts p WHERE p.uid=u.id AND p.story=1 AND p.created>? ORDER BY p.created DESC LIMIT 1) AS story_created,
                    (SELECT m.body FROM messages m WHERE (m.uid=u.id AND m.target=?) OR (m.uid=? AND m.target=u.id) ORDER BY m.created DESC,m.id DESC LIMIT 1) AS last_message,
                    (SELECT m.created FROM messages m WHERE (m.uid=u.id AND m.target=?) OR (m.uid=? AND m.target=u.id) ORDER BY m.created DESC,m.id DESC LIMIT 1) AS last_created,
                    (SELECT m.uid FROM messages m WHERE (m.uid=u.id AND m.target=?) OR (m.uid=? AND m.target=u.id) ORDER BY m.created DESC,m.id DESC LIMIT 1) AS last_sender,
                    (SELECT COUNT(*) FROM messages m WHERE m.uid=u.id AND m.target=? AND m.seen=0) AS unread
                    FROM users u LEFT JOIN presence pr ON pr.uid=u.id WHERE u.id<>?
                    ORDER BY COALESCE(last_created,0) DESC,u.username COLLATE NOCASE''',
                    (time.time()-90,time.time()-86400,time.time()-86400,time.time()-86400,uid,uid,uid,uid,uid,uid,uid,uid))
                self.reply(people); return
            if path=='/api/comments':
                self.reply(rows(c,'SELECT c.*,u.username FROM comments c JOIN users u ON u.id=c.uid WHERE pid=? ORDER BY c.id',(q.get('id',['0'])[0],))); return
            if path=='/api/messages':
                target=int(q.get('user',['0'])[0])
                c.execute('UPDATE messages SET seen=1 WHERE uid=? AND target=? AND seen=0',(target,uid))
                c.execute("UPDATE notifications SET seen=1 WHERE uid=? AND actor=? AND body='sent you a message' AND seen=0",(uid,target)); c.commit()
                self.reply(rows(c,'SELECT * FROM messages WHERE (uid=? AND target=?) OR (uid=? AND target=?) ORDER BY id',(uid,target,target,uid))); return
            self.reply({'error':'Not found'},404)
    def do_POST(self):
        path=urlparse(self.path).path
        try:
            n=int(self.headers.get('Content-Length','0'))
            if n>22*1024*1024: raise ValueError('File too large.')
            d=json.loads(self.rfile.read(n) or b'{}'); now=time.time()
            with db() as c:
                uid=self.uid(c)
                if path in ('/api/register','/api/login'):
                    password=str(d.get('password','')); email=str(d.get('email','')).strip().lower()
                    if path.endswith('register'):
                        name=str(d.get('username','')).strip()
                        if not re.fullmatch(r'[a-zA-Z0-9_.]{3,24}',name): raise ValueError('Username: 3–24 letters, numbers, dots or underscores.')
                        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email): raise ValueError('Enter a valid email.')
                        if len(password)<8: raise ValueError('Password needs at least 8 characters.')
                        uid=c.execute('INSERT INTO users(username,email,pass) VALUES(?,?,?)',(name,email,hashpass(password))).lastrowid
                    else:
                        u=c.execute('SELECT * FROM users WHERE email=?',(email,)).fetchone()
                        if not u or not u['pass'] or not hmac.compare_digest(hashpass(password,u['pass'].split(':')[0]),u['pass']): raise ValueError('Incorrect email or password.')
                        uid=u['id']
                    token=secrets.token_urlsafe(32); c.execute('INSERT INTO sessions VALUES(?,?,?)',(token,uid,now+86400*14)); c.commit(); self.reply({'ok':True},cookie='pistagram='+token+'; Path=/; HttpOnly; SameSite=Lax; Max-Age=1209600'); return
                if not uid: self.reply({'error':'Please log in first.'},401); return
                if path=='/api/logout':
                    co=SimpleCookie(self.headers.get('Cookie','')); c.execute('DELETE FROM sessions WHERE token=?',(co['pistagram'].value,)); c.commit(); self.reply({'ok':True},cookie='pistagram=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax'); return
                if path=='/api/post':
                    url,kind=media(d.get('media'))
                    music_url=''
                    if d.get('music'):
                        if not bool(d.get('story')): raise ValueError('Music can be added to stories only.')
                        music_url,music_kind=media(d.get('music'))
                        if music_kind!='audio': raise ValueError('Choose an audio file for story music.')
                    c.execute('INSERT INTO posts(uid,media,kind,caption,created,story,music) VALUES(?,?,?,?,?,?,?)',(uid,url,kind,str(d.get('caption',''))[:2200],now,int(bool(d.get('story'))),music_url))
                elif path=='/api/profile':
                    bio=str(d.get('bio',''))[:160]; avatar=d.get('avatar');
                    if avatar:
                        url,kind=media(avatar)
                        if kind!='image': raise ValueError('Choose an image for your profile.')
                        c.execute('UPDATE users SET avatar=? WHERE id=?',(url,uid))
                    c.execute('UPDATE users SET bio=? WHERE id=?',(bio,uid))
                elif path in ('/api/like','/api/comment'):
                    pid=int(d.get('id',0)); p=c.execute('SELECT uid FROM posts WHERE id=?',(pid,)).fetchone()
                    if not p: raise ValueError('Post not found.')
                    if path=='/api/like':
                        exists=c.execute('SELECT 1 FROM likes WHERE uid=? AND pid=?',(uid,pid)).fetchone()
                        if exists: c.execute('DELETE FROM likes WHERE uid=? AND pid=?',(uid,pid))
                        else: c.execute('INSERT INTO likes VALUES(?,?)',(uid,pid)); notify(c,p['uid'],uid,'liked your post')
                    else:
                        body=str(d.get('body','')).strip()[:1000]
                        if not body: raise ValueError('Write a comment.')
                        c.execute('INSERT INTO comments(uid,pid,body,created) VALUES(?,?,?,?)',(uid,pid,body,now)); is_story=c.execute('SELECT story FROM posts WHERE id=?',(pid,)).fetchone()['story']; notify(c,p['uid'],uid,'replied to your story' if is_story else 'commented on your post')
                elif path=='/api/follow':
                    target=int(d.get('user',0))
                    if target==uid or not public(c,target): raise ValueError('Invalid user.')
                    if c.execute('SELECT 1 FROM follows WHERE uid=? AND target=?',(uid,target)).fetchone(): c.execute('DELETE FROM follows WHERE uid=? AND target=?',(uid,target))
                    else:
                        already_follows_back=bool(c.execute('SELECT 1 FROM follows WHERE uid=? AND target=?',(target,uid)).fetchone())
                        c.execute('INSERT INTO follows VALUES(?,?)',(uid,target))
                        notify(c,target,uid,'followed you back' if already_follows_back else 'started following you')
                elif path=='/api/message':
                    target=int(d.get('user',0)); body=str(d.get('body','')).strip()[:2000]
                    if not public(c,target) or not body: raise ValueError('Choose a user and write a message.')
                    c.execute('INSERT INTO messages(uid,target,body,created) VALUES(?,?,?,?)',(uid,target,body,now)); notify(c,target,uid,'sent you a message')
                elif path=='/api/seen': c.execute('UPDATE notifications SET seen=1 WHERE uid=?',(uid,))
                elif path=='/api/delete': c.execute('DELETE FROM posts WHERE id=? AND uid=?',(int(d.get('id',0)),uid))
                else: self.reply({'error':'Not found'},404); return
                c.commit(); self.reply({'ok':True})
        except sqlite3.IntegrityError: self.reply({'error':'Username or email already exists.'},400)
        except (ValueError,TypeError,KeyError) as e: self.reply({'error':str(e)},400)
if __name__=='__main__':
    init(); print('Pistagram running at http://localhost:8000'); ThreadingHTTPServer(('127.0.0.1',8000),Handler).serve_forever()
