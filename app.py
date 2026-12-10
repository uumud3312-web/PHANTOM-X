
import os
from flask import Flask, render_template_string
from flask_socketio import SocketIO, emit

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "zaloo-chat-dev")

socketio = SocketIO(app)

HTML = """
<!DOCTYPE html>
<html lang="az">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ZALOO</title>
<style>
*{box-sizing:border-box}
body{
 margin:0;background:#061513;color:#f4fff9;
 font-family:Arial,sans-serif;
}
header{
 height:82px;display:flex;align-items:center;
 justify-content:space-between;padding:12px 18px;
 border-bottom:1px solid #183b30;
}
.logo{font-size:38px;font-weight:900;letter-spacing:-2px}
.logo span{color:#16e879}
.actions{display:flex;gap:19px;align-items:center}
.actions button{
 background:none;border:0;color:white;font-size:27px;
}
.tabs{
 display:flex;justify-content:space-around;
 border-bottom:1px solid #244238;
}
.tab{
 flex:1;text-align:center;padding:20px 3px;
 color:#c6d5ce;font-size:15px;font-weight:bold;
 border-bottom:4px solid transparent;
}
.tab.active{color:#18e879;border-color:#18e879}
#searchBox{display:none;padding:12px}
#searchBox input{
 width:100%;padding:13px;border-radius:12px;
 background:#15332e;color:white;border:1px solid #31594c;
}
#chatList{padding:5px 15px 100px}
.chat{
 display:flex;align-items:center;gap:14px;
 padding:15px 3px;border-bottom:1px solid #1a352e;
 cursor:pointer;
}
.avatar{
 width:65px;height:65px;border-radius:50%;
 background:#075b43;display:flex;align-items:center;
 justify-content:center;font-size:25px;font-weight:bold;
 color:#21ed83;flex-shrink:0;
 border:2px solid #168d5c;
}
.info{flex:1;min-width:0}
.info strong{font-size:19px}
.preview{color:#b5c9c0;margin-top:7px;font-size:15px}
.time{color:#9aafa5;font-size:13px}
.fab{
 position:fixed;right:25px;bottom:28px;
 width:75px;height:75px;border:0;border-radius:50%;
 background:#13e77b;color:#00291c;font-size:35px;
 box-shadow:0 5px 25px #00c86b44;
}
.menu{
 display:none;position:absolute;right:12px;top:70px;
 width:245px;background:#102c25;
 border:1px solid #16d879;border-radius:18px;
 z-index:10;overflow:hidden;
}
.menu div{padding:16px;font-size:16px}
.menu div:active{background:#1a4938}
#room{
 display:none;position:fixed;inset:0;background:#071714;
 z-index:20;flex-direction:column;
}
.roomhead{
 display:flex;align-items:center;gap:14px;
 padding:15px;background:#102b25;
}
.roomhead button{background:none;color:white;border:0;font-size:25px}
#messages{flex:1;overflow-y:auto;padding:15px}
.bubble{
 background:#164b37;padding:12px 15px;
 border-radius:14px;margin:9px 0;max-width:85%;
 width:fit-content;overflow-wrap:anywhere;
}
.bubble small{display:block;color:#6ff2a8;margin-bottom:5px}
.sendbar{
 display:flex;gap:8px;padding:12px;
 background:#102b25;
}
.sendbar input{
 min-width:0;flex:1;padding:15px;border-radius:15px;
 border:1px solid #31574a;background:#193c34;color:white;
 font-size:16px;
}
.sendbar button{
 width:53px;border:0;border-radius:14px;
 background:#10df79;color:#00331e;font-size:23px;
}
.empty{text-align:center;color:#9eb5aa;margin-top:70px}
</style>
</head>
<body>

<header>
 <div class="logo">ZAL<span>OO</span></div>
 <div class="actions">
  <button onclick="document.getElementById('photo').click()">▣</button>
  <button onclick="toggleSearch()">⌕</button>
  <button onclick="toggleMenu()">⋮</button>
 </div>
</header>

<div class="menu" id="menu">
 <div onclick="club()">👥　ZALOO CLUB　›</div>
 <div onclick="showTab('Kanallar')">📢　Kanallar</div>
 <div onclick="showTab('Qruplar')">👨‍👩‍👧　Qruplar</div>
 <div onclick="alert('Seçilmişlər')">☆　Seçilmişlər</div>
 <div onclick="alert('Qoşulu cihazlar')">▣　Qoşulu cihazlar</div>
 <div onclick="alert('Parametrlər')">⚙　Parametrlər</div>
 <div onclick="alert('Təhlükəsizlik')">◇　Təhlükəsizlik</div>
</div>

<div id="searchBox">
 <input id="search" placeholder="Söhbətlərdə axtar..." oninput="filterChats()">
</div>

<nav class="tabs">
 <div class="tab active" onclick="showTab('Söhbətlər',this)">☏ Söhbətlər</div>
 <div class="tab" onclick="showTab('Qruplar',this)">👥 Qruplar</div>
 <div class="tab" onclick="showTab('Kanallar',this)">◉ Kanallar</div>
</nav>

<div id="chatList"></div>

<button class="fab" onclick="newChat()">＋</button>

<div id="room">
 <div class="roomhead">
  <button onclick="closeRoom()">‹</button>
  <div class="avatar" id="roomAvatar">Z</div>
  <div>
   <strong id="roomName">Söhbət</strong>
   <div style="color:#24df88;font-size:13px">● ZALOO</div>
  </div>
 </div>
 <div id="messages"></div>
 <div class="sendbar">
  <input id="messageInput" placeholder="Mesaj yaz..."
   onkeydown="if(event.key==='Enter')sendMessage()">
  <button onclick="sendMessage()">➤</button>
 </div>
</div>

<input type="file" id="photo" accept="image/*" capture="environment" hidden>

<script src="/socket.io/socket.io.js"></script>
<script>
const socket=io();
let currentTab='Söhbətlər';
let currentRoom='';
let chats=[
 {name:'Rəşad',text:'Axşam görüşərik.',time:'12:14',icon:'R',type:'Söhbətlər'},
 {name:'Aysel',text:'Tamam, göndər.',time:'11:47',icon:'A',type:'Söhbətlər'},
 {name:'İş qrupu',text:'Elvin: Yeni plan hazırdır.',time:'10:32',icon:'👥',type:'Qruplar'},
 {name:'Pajero iO Club',text:'Şəkil göndərildi',time:'Dünən',icon:'🚙',type:'Qruplar'},
 {name:'ZALOO Dəstək',text:'Hər zaman kömək etməyə hazırıq.',time:'Dünən',icon:'∞',type:'Söhbətlər'}
];

function renderChats(){
 const list=document.getElementById('chatList');
 list.innerHTML='';
 const q=(document.getElementById('search').value||'').toLowerCase();
 const filtered=chats.filter(c=>
 (currentTab==='Söhbətlər'?c.type==='Söhbətlər':c.type===currentTab)
 &&c.name.toLowerCase().includes(q));
 if(!filtered.length){
 list.innerHTML='<div class="empty">Burada hələ heç nə yoxdur.</div>';
 return;
 }
 filtered.forEach(c=>{
 const el=document.createElement('div');
 el.className='chat';
 const av=document.createElement('div');
 av.className='avatar';av.textContent=c.icon;
 const info=document.createElement('div');info.className='info';
 const strong=document.createElement('strong');strong.textContent=c.name;
 const preview=document.createElement('div');
 preview.className='preview';preview.textContent=c.text;
 const time=document.createElement('div');
 time.className='time';time.textContent=c.time;
 info.append(strong,preview);el.append(av,info,time);
 el.onclick=()=>openRoom(c.name,c.icon);
 list.appendChild(el);
 });
}
function showTab(tab,el){
 currentTab=tab;
 document.querySelectorAll('.tab').forEach(x=>x.classList.remove('active'));
 if(el)el.classList.add('active');
 else document.querySelectorAll('.tab').forEach(x=>{
 if(x.textContent.includes(tab))x.classList.add('active');
 });
 renderChats();
}
function toggleMenu(){
 const m=document.getElementById('menu');
 m.style.display=m.style.display==='block'?'none':'block';
}
function toggleSearch(){
 const s=document.getElementById('searchBox');
 s.style.display=s.style.display==='block'?'none':'block';
}
function filterChats(){renderChats()}
function newChat(){
 const name=prompt('Yeni söhbətin adını yaz:');
 if(!name||!name.trim())return;
 const n=name.trim();
 if(!chats.some(c=>c.name===n)){
 chats.unshift({name:n,text:'Yeni söhbət',time:'İndi',icon:n[0].toUpperCase(),type:'Söhbətlər'});
 }
 showTab('Söhbətlər');
 openRoom(n,n[0].toUpperCase());
}
function club(){toggleMenu();alert('ZALOO CLUB tezliklə!')}
function openRoom(name,icon){
 currentRoom=name;
 document.getElementById('roomName').textContent=name;
 document.getElementById('roomAvatar').textContent=icon;
 document.getElementById('room').style.display='flex';
 document.getElementById('messages').innerHTML='';
}
function closeRoom(){
 document.getElementById('room').style.display='none';
}
function sendMessage(){
 const input=document.getElementById('messageInput');
 const text=input.value.trim();
 if(!text)return;
 const name=localStorage.getItem('zalooName')||'Qonaq';
 socket.emit('message',{name:name,text:text,room:currentRoom});
 input.value='';
}
socket.on('message',data=>{
 const box=document.getElementById('messages');
 if(data.room && data.room!==currentRoom)return;
 const bubble=document.createElement('div');
 bubble.className='bubble';
 const author=document.createElement('small');
 author.textContent=data.name||'Qonaq';
 const body=document.createElement('div');
 body.textContent=data.text||'';
 bubble.append(author,body);
 box.appendChild(bubble);
 box.scrollTop=box.scrollHeight;
 const c=chats.find(x=>x.name===currentRoom);
 if(c){c.text=(data.name||'')+': '+data.text;c.time='İndi';renderChats()}
});
document.getElementById('photo').addEventListener('change',e=>{
 if(e.target.files.length)alert('Foto seçildi. Foto göndərmə funksiyasını növbəti mərhələdə qoşacağıq.');
});
renderChats();
</script>
</body>
</html>
"""

@app.route("/")
def home():
    return render_template_string(HTML)

@socketio.on("message")
def handle_message(data):
    name = str(data.get("name", "Qonaq"))[:40]
    message = str(data.get("text", ""))[:2000]
    room = str(data.get("room", ""))[:100]

    if message.strip():
        emit("message", {
            "name": name,
            "text": message,
            "room": room
        }, broadcast=True)

if __name__ == "__main__":
    socketio.run(
        app,
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000))
    )
