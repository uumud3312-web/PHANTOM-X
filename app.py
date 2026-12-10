
import os
import uuid
from datetime import datetime, timezone
from functools import wraps

import cloudinary
import cloudinary.uploader
from flask import (
    Flask, request, jsonify, session,
    render_template_string
)
from flask_socketio import SocketIO, emit, join_room
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-secret")
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL", "sqlite:///zaloo.db"
).replace("postgres://", "postgresql://", 1)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024

db = SQLAlchemy(app)
socketio = SocketIO(app, cors_allowed_origins=[])

# Optional Cloudinary media storage
CLOUDINARY_READY = all([
    os.environ.get("CLOUDINARY_CLOUD_NAME"),
    os.environ.get("CLOUDINARY_API_KEY"),
    os.environ.get("CLOUDINARY_API_SECRET")
])

if CLOUDINARY_READY:
    cloudinary.config(
        cloud_name=os.environ["CLOUDINARY_CLOUD_NAME"],
        api_key=os.environ["CLOUDINARY_API_KEY"],
        api_secret=os.environ["CLOUDINARY_API_SECRET"],
        secure=True
    )


# DATABASE MODELS

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(40), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))


class Chat(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    kind = db.Column(db.String(20), default="chat")
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))


class Member(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    chat_id = db.Column(db.Integer, db.ForeignKey("chat.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    __table_args__ = (
        db.UniqueConstraint("chat_id", "user_id"),
    )


class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    chat_id = db.Column(db.Integer, db.ForeignKey("chat.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    body = db.Column(db.Text, nullable=False)
    media_url = db.Column(db.String(1000))
    media_type = db.Column(db.String(30))
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))


with app.app_context():
    db.create_all()


# HELPERS

def current_user():
    uid = session.get("user_id")
    return db.session.get(User, uid) if uid else None


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            return jsonify({"error": "Giriş tələb olunur"}), 401
        return fn(*args, **kwargs)
    return wrapper


def is_member(chat_id, user_id):
    return Member.query.filter_by(
        chat_id=chat_id, user_id=user_id
    ).first() is not None


def chat_json(chat):
    last = Message.query.filter_by(chat_id=chat.id).order_by(
        Message.id.desc()
    ).first()

    return {
        "id": chat.id,
        "title": chat.title,
        "kind": chat.kind,
        "last_message": last.body if last else "Yeni söhbət",
        "last_at": last.created_at.isoformat() if last else ""
    }


# AUTHENTICATION

@app.route("/api/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))

    if len(username) < 3 or len(username) > 40:
        return jsonify({"error": "Ad 3-40 simvol olmalıdır"}), 400

    if len(password) < 8:
        return jsonify({"error": "Şifrə ən azı 8 simvol olmalıdır"}), 400

    if User.query.filter_by(username=username).first():
        return jsonify({"error": "Bu istifadəçi adı artıq mövcuddur"}), 409

    user = User(
        username=username,
        password=generate_password_hash(password)
    )
    db.session.add(user)
    db.session.commit()
    session["user_id"] = user.id

    return jsonify({"ok": True, "username": user.username})


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))

    user = User.query.filter_by(username=username).first()

    if not user or not check_password_hash(user.password, password):
        return jsonify({"error": "Ad və ya şifrə yanlışdır"}), 401

    session.clear()
    session["user_id"] = user.id
    return jsonify({"ok": True, "username": user.username})


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/me")
def me():
    user = current_user()
    if not user:
        return jsonify({"logged_in": False})
    return jsonify({"logged_in": True, "username": user.username})


# USERS

@app.route("/api/users")
@login_required
def search_users():
    q = request.args.get("q", "").strip()
    if len(q) < 2:
        return jsonify([])

    users = User.query.filter(
        User.username.ilike(f"%{q}%"),
        User.id != current_user().id
    ).limit(20).all()

    return jsonify([{"id": u.id, "username": u.username} for u in users])


# CHATS

@app.route("/api/chats", methods=["GET"])
@login_required
def get_chats():
    user = current_user()
    memberships = Member.query.filter_by(user_id=user.id).all()
    ids = [m.chat_id for m in memberships]
    chats = Chat.query.filter(Chat.id.in_(ids)).all() if ids else []
    chats.sort(
        key=lambda c: (
            Message.query.filter_by(chat_id=c.id).order_by(
                Message.id.desc()
            ).first().created_at
            if Message.query.filter_by(chat_id=c.id).first()
            else c.created_at
        ),
        reverse=True
    )
    return jsonify([chat_json(c) for c in chats])


@app.route("/api/chats", methods=["POST"])
@login_required
def create_chat():
    data = request.get_json(silent=True) or {}
    title = str(data.get("title", "")).strip()[:100]
    kind = str(data.get("kind", "chat"))
    target = data.get("user_id")

    if not title:
        return jsonify({"error": "Ad daxil edin"}), 400

    if kind not in ("chat", "group", "channel"):
        return jsonify({"error": "Yanlış bölmə"}), 400

    user = current_user()
    chat = Chat(title=title, kind=kind, created_by=user.id)
    db.session.add(chat)
    db.session.flush()

    db.session.add(Member(chat_id=chat.id, user_id=user.id))

    if kind == "chat" and target:
        other = db.session.get(User, int(target))
        if not other or other.id == user.id:
            db.session.rollback()
            return jsonify({"error": "İstifadəçi tapılmadı"}), 404
        db.session.add(Member(chat_id=chat.id, user_id=other.id))

    db.session.commit()
    return jsonify(chat_json(chat)), 201


@app.route("/api/chats/<int:chat_id>/members", methods=["POST"])
@login_required
def add_member(chat_id):
    chat = db.session.get(Chat, chat_id)
    user = current_user()
    data = request.get_json(silent=True) or {}

    if not chat or chat.kind == "chat":
        return jsonify({"error": "Qrup tapılmadı"}), 404

    if chat.created_by != user.id:
        return jsonify({"error": "Yalnız qrup yaradıcısı üzv əlavə edə bilər"}), 403

    try:
        uid = int(data.get("user_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "İstifadəçi ID-si yanlışdır"}), 400

    target = db.session.get(User, uid)
    if not target:
        return jsonify({"error": "İstifadəçi tapılmadı"}), 404

    if not is_member(chat_id, uid):
        db.session.add(Member(chat_id=chat_id, user_id=uid))
        db.session.commit()

    return jsonify({"ok": True})


# MESSAGES

@app.route("/api/messages/<int:chat_id>")
@login_required
def get_messages(chat_id):
    user = current_user()

    if not is_member(chat_id, user.id):
        return jsonify({"error": "İcazə yoxdur"}), 403

    messages = Message.query.filter_by(chat_id=chat_id).order_by(
        Message.id.asc()
    ).limit(300).all()

    return jsonify([{
        "id": m.id,
        "sender": db.session.get(User, m.user_id).username,
        "body": m.body,
        "media_url": m.media_url,
        "media_type": m.media_type,
        "created_at": m.created_at.isoformat()
    } for m in messages])


def save_message(chat_id, body, media_url=None, media_type=None):
    user = current_user()
    if not user or not is_member(chat_id, user.id):
        return None

    body = str(body or "").strip()[:5000]
    if not body and not media_url:
        return None

    msg = Message(
        chat_id=chat_id,
        user_id=user.id,
        body=body,
        media_url=media_url,
        media_type=media_type
    )
    db.session.add(msg)
    db.session.commit()

    return {
        "id": msg.id,
        "chat_id": chat_id,
        "sender": user.username,
        "body": msg.body,
        "media_url": msg.media_url,
        "media_type": msg.media_type,
        "created_at": msg.created_at.isoformat()
    }


@app.route("/api/upload/<int:chat_id>", methods=["POST"])
@login_required
def upload_media(chat_id):
    user = current_user()

    if not is_member(chat_id, user.id):
        return jsonify({"error": "İcazə yoxdur"}), 403

    if not CLOUDINARY_READY:
        return jsonify({
            "error": "Media saxlamaq üçün Cloudinary hesabını qoşmaq lazımdır"
        }), 503

    file = request.files.get("file")
    if not file:
        return jsonify({"error": "Fayl seçilməyib"}), 400

    mimetype = file.mimetype or ""
    if not (
        mimetype.startswith("image/")
        or mimetype.startswith("video/")
        or mimetype.startswith("audio/")
    ):
        return jsonify({"error": "Bu fayl növünə icazə yoxdur"}), 400

    try:
        result = cloudinary.uploader.upload(
            file,
            resource_type="auto",
            folder="zaloo",
            public_id=uuid.uuid4().hex
        )

        url = result["secure_url"]
        media_type = mimetype.split("/")[0]

        data = save_message(
            chat_id,
            "",
            media_url=url,
            media_type=media_type
        )

        if not data:
            return jsonify({"error": "Mesaj yazılmadı"}), 400

        socketio.emit("new_message", data, room=f"chat_{chat_id}")
        return jsonify(data), 201

    except Exception:
        app.logger.exception("Media upload failed")
        return jsonify({"error": "Fayl göndərilmədi"}), 500


# SOCKET REAL-TIME MESSAGING

@socketio.on("join_chat")
def socket_join(data):
    user = current_user()
    if not user:
        return

    try:
        chat_id = int(data.get("chat_id"))
    except (TypeError, ValueError, AttributeError):
        return

    if is_member(chat_id, user.id):
        join_room(f"chat_{chat_id}")


@socketio.on("send_message")
def socket_message(data):
    user = current_user()
    if not user:
        return

    try:
        chat_id = int(data.get("chat_id"))
    except (TypeError, ValueError, AttributeError):
        return

    if not is_member(chat_id, user.id):
        return

    result = save_message(chat_id, data.get("body"))
    if result:
        socketio.emit("new_message", result, room=f"chat_{chat_id}")


# WEBRTC SIGNALING

@socketio.on("call_signal")
def call_signal(data):
    user = current_user()
    if not user:
        return

    try:
        chat_id = int(data.get("chat_id"))
    except (TypeError, ValueError, AttributeError):
        return

    if not is_member(chat_id, user.id):
        return

    event = data.get("event")
    if event not in ("offer", "answer", "ice", "hangup"):
        return

    payload = {
        "event": event,
        "from": user.username,
        "payload": data.get("payload")
    }

    emit("call_signal", payload, room=f"chat_{chat_id}", include_self=False)


# FRONTEND

HTML = r"""
<!DOCTYPE html>
<html lang="az">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#061512">
<title>ZALOO</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#061512;color:#f5fff9;font-family:Arial}
header{height:78px;display:flex;align-items:center;justify-content:space-between;padding:0 16px;border-bottom:1px solid #244238}
.logo{font-size:37px;font-weight:900;letter-spacing:-2px}
.logo span{color:#18e879}
button{cursor:pointer}
.actions{display:flex;gap:12px}
.actions button,.back{background:none;color:white;border:0;font-size:25px}
.tabs{display:flex;border-bottom:1px solid #244238}
.tab{flex:1;text-align:center;padding:19px 2px;color:#bdd0c5;border-bottom:3px solid transparent}
.tab.active{color:#18e879;border-color:#18e879}
#searchBox{display:none;padding:12px}
input{font-size:16px}
#search{width:100%;padding:13px;border-radius:12px;background:#15332c;color:white;border:1px solid #31594c}
#chatList{padding:6px 14px 100px}
.chat{display:flex;align-items:center;gap:13px;padding:14px 3px;border-bottom:1px solid #1a352e}
.avatar{width:60px;height:60px;border-radius:50%;background:#075b43;color:#25ed88;display:flex;align-items:center;justify-content:center;font-size:24px;flex-shrink:0}
.info{flex:1;min-width:0}
.preview{color:#a9beb3;margin-top:7px;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.time{color:#91a99d;font-size:11px}
.empty{text-align:center;color:#9ab0a4;margin-top:85px;line-height:1.8}
.fab{position:fixed;right:23px;bottom:25px;width:70px;height:70px;border:0;border-radius:50%;background:#16e879;color:#00321d;font-size:36px}
.menu{display:none;position:absolute;right:10px;top:68px;background:#102c25;border:1px solid #16d879;border-radius:14px;width:230px;z-index:5}
.menu div{padding:15px}
#room{display:none;position:fixed;inset:0;background:#071714;z-index:10;flex-direction:column}
.roomhead{display:flex;align-items:center;gap:12px;padding:12px;background:#102b25}
.roomhead .avatar{width:48px;height:48px}
#messages{flex:1;overflow-y:auto;padding:13px}
.bubble{background:#164b37;padding:11px 14px;border-radius:13px;margin:8px 0;max-width:85%;width:fit-content;overflow-wrap:anywhere}
.bubble small{display:block;color:#75eeaa;margin-bottom:5px}
.bubble img,.bubble video{max-width:100%;border-radius:10px}
.sendbar{display:flex;gap:6px;padding:10px;background:#102b25;align-items:center}
.sendbar input{flex:1;min-width:0;padding:13px;border-radius:13px;background:#193c34;border:1px solid #31574a;color:white}
.sendbar button{background:#16e879;color:#00321d;border:0;border-radius:12px;padding:12px;font-size:18px}
#auth{position:fixed;inset:0;background:#061512;z-index:30;display:flex;align-items:center;justify-content:center;padding:22px}
.authbox{width:100%;max-width:390px;background:#102b25;padding:25px;border-radius:20px}
.authbox input{width:100%;padding:14px;margin:8px 0;border:1px solid #31574a;border-radius:10px;background:#193c34;color:white}
.authbox button{width:100%;padding:14px;background:#16e879;border:0;border-radius:10px;margin-top:9px;font-weight:bold}
#callPanel{display:none;position:fixed;inset:0;background:#061512;z-index:25;align-items:center;justify-content:center;flex-direction:column;gap:15px}
#remoteVideo{width:100%;max-height:65vh;background:#193c34}
#localVideo{width:110px;position:absolute;right:15px;top:15px}
.callbuttons button{padding:14px;border-radius:50%;border:0;margin:5px}
</style>
</head>
<body>

<div id="auth">
 <div class="authbox">
  <div class="logo">ZAL<span>OO</span></div>
  <h2 id="authTitle">ZALOO-ya xoş gəldin</h2>
  <input id="username" placeholder="İstifadəçi adı">
  <input id="password" type="password" placeholder="Şifrə">
  <button onclick="authenticate('login')">Daxil ol</button>
  <button onclick="authenticate('register')">Qeydiyyatdan keç</button>
  <p id="authError"></p>
 </div>
</div>

<header>
 <div class="logo">ZAL<span>OO</span></div>
 <div class="actions">
  <button onclick="openSearch()">⌕</button>
  <button onclick="toggleMenu()">⋮</button>
 </div>
</header>

<div class="menu" id="menu">
 <div onclick="createChat('group')">👥 ZALOO CLUB / Qrup yarat</div>
 <div onclick="createChat('channel')">📢 Kanal yarat</div>
 <div onclick="findUser()">🔎 İstifadəçi tap</div>
 <div onclick="logout()">Çıxış</div>
</div>

<div id="searchBox">
 <input id="search" placeholder="Söhbət axtar..." oninput="renderChats()">
</div>

<nav class="tabs">
 <div class="tab active" onclick="switchTab('chat',this)">☏ Söhbətlər</div>
 <div class="tab" onclick="switchTab('group',this)">👥 Qruplar</div>
 <div class="tab" onclick="switchTab('channel',this)">◉ Kanallar</div>
</nav>

<div id="chatList"></div>
<button class="fab" onclick="newChat()">＋</button>

<div id="room">
 <div class="roomhead">
  <button class="back" onclick="closeRoom()">‹</button>
  <div class="avatar" id="roomAvatar">Z</div>
  <div style="flex:1"><b id="roomName"></b><div style="color:#20e77d;font-size:12px">ZALOO</div></div>
  <button onclick="startCall(false)">☎</button>
  <button onclick="startCall(true)">▣</button>
  <button onclick="document.getElementById('mediaFile').click()">＋</button>
 </div>
 <div id="messages"></div>
 <div class="sendbar">
  <button onclick="recordVoice()">🎙</button>
  <input id="messageInput" placeholder="Mesaj yaz..." onkeydown="if(event.key==='Enter')sendMessage()">
  <button onclick="sendMessage()">➤</button>
 </div>
</div>

<input type="file" id="mediaFile" accept="image/*,video/*,audio/*" hidden onchange="uploadMedia(this.files[0])">

<div id="callPanel">
 <video id="remoteVideo" autoplay playsinline></video>
 <video id="localVideo" autoplay muted playsinline></video>
 <div id="callStatus">Zəng</div>
 <div class="callbuttons">
  <button onclick="endCall()" style="background:#e34b4b;color:white">☎</button>
  <button onclick="toggleCamera()">📷</button>
  <button onclick="toggleMic()">🎙</button>
 </div>
</div>

<script src="/socket.io/socket.io.js"></script>
<script>
const socket=io();
let me=null,chats=[],tab='chat',room=null;
let pc=null,stream=null,callVideo=false,recorder=null,voiceParts=[];
const rtcConfig={iceServers:[{urls:'stun:stun.l.google.com:19302'}]};

async function api(url,options={}) {
 const r=await fetch(url,{credentials:'same-origin',...options});
 const data=await r.json();
 if(!r.ok)throw new Error(data.error||'Xəta baş verdi');
 return data;
}

async function authenticate(mode){
 try{
  const data=await api('/api/'+mode,{
   method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({
    username:document.getElementById('username').value,
    password:document.getElementById('password').value
   })
  });
  me=data.username;
  document.getElementById('auth').style.display='none';
  await loadChats();
 }catch(e){document.getElementById('authError').textContent=e.message}
}

async function checkAuth(){
 const data=await api('/api/me');
 if(data.logged_in){
  me=data.username;
  document.getElementById('auth').style.display='none';
  await loadChats();
 }
}

async function logout(){
 await api('/api/logout',{method:'POST'});
 location.reload();
}

async function loadChats(){
 chats=await api('/api/chats');
 renderChats();
}

function switchTab(value,el){
 tab=value;
 document.querySelectorAll('.tab').forEach(x=>x.classList.remove('active'));
 el.classList.add('active');
 renderChats();
}

function renderChats(){
 const list=document.getElementById('chatList');
 list.innerHTML='';
 const q=document.getElementById('search').value.toLowerCase();
 const filtered=chats.filter(c=>c.kind===tab&&c.title.toLowerCase().includes(q));
 if(!filtered.length){
  list.innerHTML='<div class="empty">Burada hələ heç nə yoxdur.<br>＋ düyməsi ilə başla.</div>';
  return;
 }
 filtered.forEach(c=>{
  const el=document.createElement('div');el.className='chat';
  const av=document.createElement('div');av.className='avatar';av.textContent=c.title[0].toUpperCase();
  const info=document.createElement('div');info.className='info';
  const title=document.createElement('b');title.textContent=c.title;
  const preview=document.createElement('div');preview.className='preview';preview.textContent=c.last_message;
  const time=document.createElement('div');time.className='time';time.textContent=c.last_at?new Date(c.last_at).toLocaleString():'';
  info.append(title,preview);el.append(av,info,time);
  el.onclick=()=>openRoom(c);list.append(el);
 });
}

function openSearch(){
 const s=document.getElementById('searchBox');
 s.style.display=s.style.display==='block'?'none':'block';
}

function toggleMenu(){
 const m=document.getElementById('menu');
 m.style.display=m.style.display==='block'?'none':'block';
}

async function createChat(kind){
 const title=prompt(kind==='group'?'Qrupun adını yaz:':'Kanalın adını yaz:');
 if(!title)return;
 try{
  await api('/api/chats',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title,kind})});
  await loadChats();
  tab=kind;
  document.querySelectorAll('.tab').forEach(x=>x.classList.toggle('active',x.textContent.includes(kind)));
  renderChats();
 }catch(e){alert(e.message)}
}

async function newChat(){
 const name=prompt('İstifadəçi adını yaz:');
 if(!name)return;
 try{
  const users=await api('/api/users?q='+encodeURIComponent(name));
  if(!users.length){alert('İstifadəçi tapılmadı. Əvvəl qeydiyyatdan keçməlidir.');return}
  if(users.length>1){alert('Bir neçə nəticə tapıldı. Daha dəqiq ad yaz.');return}
  const c=await api('/api/chats',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title:users[0].username,kind:'chat',user_id:users[0].id})});
  await loadChats();openRoom(c);
 }catch(e){alert(e.message)}
}

async function findUser(){toggleMenu();newChat()}

async function openRoom(c){
 room=c.id;
 document.getElementById('roomName').textContent=c.title;
 document.getElementById('roomAvatar').textContent=c.title[0].toUpperCase();
 document.getElementById('room').style.display='flex';
 document.getElementById('messages').innerHTML='';
 socket.emit('join_chat',{chat_id:room});
 const msgs=await api('/api/messages/'+room);
 msgs.forEach(showMessage);
}

function closeRoom(){
 room=null;
 document.getElementById('room').style.display='none';
 loadChats();
}

function showMessage(m){
 const box=document.getElementById('messages');
 const b=document.createElement('div');b.className='bubble';
 const who=document.createElement('small');who.textContent=m.sender;
 b.append(who);
 if(m.body){const t=document.createElement('div');t.textContent=m.body;b.append(t)}
 if(m.media_url){
  let media;
  if(m.media_type==='image'){media=document.createElement('img');media.src=m.media_url}
  else if(m.media_type==='video'){media=document.createElement('video');media.src=m.media_url;media.controls=true}
  else{media=document.createElement('audio');media.src=m.media_url;media.controls=true}
  b.append(media);
 }
 box.append(b);box.scrollTop=box.scrollHeight;
}

socket.on('new_message',m=>{
 if(m.chat_id===room)showMessage(m);
 loadChats();
});

function sendMessage(){
 const input=document.getElementById('messageInput');
 const body=input.value.trim();
 if(!body||!room)return;
 socket.emit('send_message',{chat_id:room,body});
 input.value='';
}

async function uploadMedia(file){
 if(!file||!room)return;
 const form=new FormData();form.append('file',file);
 try{
  await api('/api/upload/'+room,{method:'POST',body:form});
 }catch(e){alert(e.message)}
}

async function recordVoice(){
 if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder){
  alert('Bu brauzer səs yazmağı dəstəkləmir');return;
 }
 try{
  if(recorder?.state==='recording'){recorder.stop();return}
  const audio=await navigator.mediaDevices.getUserMedia({audio:true});
  voiceParts=[];
  recorder=new MediaRecorder(audio);
  recorder.ondataavailable=e=>{if(e.data.size)voiceParts.push(e.data)};
  recorder.onstop=async()=>{
   const blob=new Blob(voiceParts,{type:recorder.mimeType||'audio/webm'});
   const file=new File([blob],'voice.webm',{type:blob.type});
   await uploadMedia(file);
   audio.getTracks().forEach(t=>t.stop());
  };
  recorder.start();
  alert('Səs yazılır. Dayandırmaq üçün 🎙 düyməsinə yenidən bas.');
 }catch(e){alert('Mikrofona icazə verilmədi')}
}

// WEBRTC CALLS

async function startCall(video){
 if(!room)return;
 try{
  callVideo=video;
  stream=await navigator.mediaDevices.getUserMedia({audio:true,video:video});
  document.getElementById('localVideo').srcObject=stream;
  document.getElementById('callPanel').style.display='flex';
  document.getElementById('callStatus').textContent='Zəng başladılır...';
  pc=new RTCPeerConnection(rtcConfig);
  stream.getTracks().forEach(t=>pc.addTrack(t,stream));
  pc.ontrack=e=>document.getElementById('remoteVideo').srcObject=e.streams[0];
  pc.onicecandidate=e=>{
   if(e.candidate)socket.emit('call_signal',{chat_id:room,event:'ice',payload:e.candidate});
  };
  const offer=await pc.createOffer();
  await pc.setLocalDescription(offer);
  socket.emit('call_signal',{chat_id:room,event:'offer',payload:offer});
  document.getElementById('callStatus').textContent='Qarşı tərəfin cavabı gözlənilir';
 }catch(e){alert('Kamera və mikrofona icazə verilmədi');endCall()}
}

socket.on('call_signal',async data=>{
 try{
  if(data.event==='offer'){
   if(!room)return;
   const accept=confirm(data.from+' sizə zəng edir. Qəbul edirsiniz?');
   if(!accept){
    socket.emit('call_signal',{chat_id:room,event:'hangup'});
    return;
   }
   callVideo=true;
   stream=await navigator.mediaDevices.getUserMedia({audio:true,video:true});
   document.getElementById('localVideo').srcObject=stream;
   document.getElementById('callPanel').style.display='flex';
   pc=new RTCPeerConnection(rtcConfig);
   stream.getTracks().forEach(t=>pc.addTrack(t,stream));
   pc.ontrack=e=>document.getElementById('remoteVideo').srcObject=e.streams[0];
   pc.onicecandidate=e=>{if(e.candidate)socket.emit('call_signal',{chat_id:room,event:'ice',payload:e.candidate})};
   await pc.setRemoteDescription(data.payload);
   const answer=await pc.createAnswer();
   await pc.setLocalDescription(answer);
   socket.emit('call_signal',{chat_id:room,event:'answer',payload:answer});
  }else if(data.event==='answer'&&pc){
   await pc.setRemoteDescription(data.payload);
   document.getElementById('callStatus').textContent='Zəng qoşuldu';
  }else if(data.event==='ice'&&pc){
   await pc.addIceCandidate(data.payload);
  }else if(data.event==='hangup'){
   endCall();
  }
 }catch(e){console.error(e);endCall()}
});

function endCall(){
 if(pc){pc.close();pc=null}
 if(stream){stream.getTracks().forEach(t=>t.stop());stream=null}
 document.getElementById('localVideo').srcObject=null;
 document.getElementById('remoteVideo').srcObject=null;
 document.getElementById('callPanel').style.display='none';
}

function toggleCamera(){
 if(stream)stream.getVideoTracks().forEach(t=>t.enabled=!t.enabled);
}
function toggleMic(){
 if(stream)stream.getAudioTracks().forEach(t=>t.enabled=!t.enabled);
}

checkAuth();
</script>
</body>
</html>
"""


@app.route("/")
def home():
    return render_template_string(HTML)


if __name__ == "__main__":
    socketio.run(
        app,
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000))
    )
