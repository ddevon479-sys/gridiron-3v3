import * as THREE from 'three';
const $=id=>document.getElementById(id);
const fields=['name','number','color','helmet','gloves','cleats','visor'];
function refresh(){ $('previewName').innerHTML=$('name').value.toUpperCase()+' <small>#'+$('number').value+'</small>'; $('avatar').style.setProperty('--jersey',$('color').value);$('avatar').style.setProperty('--helmet',$('helmet').value);$('avatar').innerHTML='<div class="avatar-arm left"></div><div class="avatar-arm right"></div><div class="avatar-body"></div><div class="avatar-head"></div><div class="avatar-helmet"></div><div class="avatar-visor"></div><div class="leg l"></div><div class="leg r"></div>'; if($('visor').value==='smoke')$('avatar').querySelector('.avatar-visor').style.background='#263b4dcc';if($('visor').value==='mirror')$('avatar').querySelector('.avatar-visor').style.background='linear-gradient(90deg,#63d5ff,#fff,#8c73ff)';}
fields.forEach(id=>$(id).addEventListener('input',refresh));$('visor').addEventListener('change',refresh);refresh();
let socket, myId, myTeam=0, state={players:{},ball:{x:0,z:0,holder:null},score:[0,0]}, scene,camera,renderer,clock,field,actors={},ballMesh,keys={},lastSend=0,px=0,pz=0,yaw=0;
$('play').onclick=()=>start();
$('back').onclick=()=>location.reload();
function toast(s){$('toast').textContent=s;setTimeout(()=>$('toast').textContent='',2600)}
function start(){
 const room=$('room').value.trim()||'OPEN-GAME';$('creator').classList.add('hidden');$('game').classList.remove('hidden');$('roomLabel').textContent=room;
 socket=new WebSocket(`${location.protocol==='https:'?'wss':'ws'}://${location.host}/ws/${encodeURIComponent(room)}`);
 socket.onopen=()=>{socket.send(JSON.stringify({type:'customize',name:$('name').value,number:+$('number').value,color:$('color').value,helmet:$('helmet').value,gloves:$('gloves').value,cleats:$('cleats').value,visor:$('visor').value}));toast('Connected to online room '+room)};
 socket.onmessage=e=>{let m=JSON.parse(e.data);if(m.type==='welcome'){myId=m.id;myTeam=m.team;toast('You are on '+(myTeam===0?'BLUE':'RED')+' TEAM');}if(m.type==='state'){state=m;renderState();}};
 socket.onclose=()=>toast('Connection closed');init3D();animate();
}
function init3D(){
 const el=$('stage');scene=new THREE.Scene();scene.background=new THREE.Color(0x152a25);scene.fog=new THREE.Fog(0x152a25,35,75);
 camera=new THREE.PerspectiveCamera(56,innerWidth/innerHeight,.1,100);camera.position.set(0,10,15);
 renderer=new THREE.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,1.7));renderer.setSize(innerWidth,innerHeight);renderer.shadowMap.enabled=true;el.appendChild(renderer.domElement);
 scene.add(new THREE.HemisphereLight(0xddeeff,0x233327,2));let sun=new THREE.DirectionalLight(0xffffff,2.2);sun.position.set(-8,18,10);sun.castShadow=true;scene.add(sun);
 let ground=new THREE.Mesh(new THREE.PlaneGeometry(80,50),new THREE.MeshStandardMaterial({color:0x173d2d,roughness:1}));ground.rotation.x=-Math.PI/2;ground.position.y=-.08;ground.receiveShadow=true;scene.add(ground);
 field=new THREE.Group();scene.add(field);
 const lineMat=new THREE.MeshBasicMaterial({color:0xdcebdc});
 function line(x,z,w,d){let m=new THREE.Mesh(new THREE.BoxGeometry(w,.025,d),lineMat);m.position.set(x,.01,z);field.add(m)}
 for(let x=-18;x<=18;x+=6){line(x,0,.08,16);let num= new THREE.Mesh(new THREE.BoxGeometry(.45,.02,.45),new THREE.MeshBasicMaterial({color:0x9bc5a7}));num.position.set(x,.03,-9);field.add(num)}
 line(0,-8,36,.12);line(0,8,36,.12);line(-18,0,.2,16);line(18,0,.2,16);
 for(let z of [-6,-3,0,3,6]){line(-18,z,.15,.07);line(18,z,.15,.07)}
 // End zones and uprights
 for(let x of [-20,20]){let zone=new THREE.Mesh(new THREE.BoxGeometry(4,.04,16),new THREE.MeshStandardMaterial({color:x<0?0x153c6a:0x5a2024}));zone.position.set(x,.0,0);scene.add(zone);let post=new THREE.Mesh(new THREE.BoxGeometry(.15,4,.15),new THREE.MeshStandardMaterial({color:0xf5d36a}));post.position.set(x,.0,-5);scene.add(post)}
 ballMesh=new THREE.Mesh(new THREE.SphereGeometry(.28,16,12),new THREE.MeshStandardMaterial({color:0x9b4f20,roughness:.8}));ballMesh.scale.set(1.4,.7,.7);scene.add(ballMesh);
 window.addEventListener('resize',()=>{camera.aspect=innerWidth/innerHeight;camera.updateProjectionMatrix();renderer.setSize(innerWidth,innerHeight)});
 window.addEventListener('keydown',e=>{keys[e.code]=true;if(['Space','ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(e.code))e.preventDefault()});
 window.addEventListener('keyup',e=>keys[e.code]=false);
}
function makePlayer(p){
 let g=new THREE.Group();let skin=new THREE.MeshStandardMaterial({color:0x9b684e,roughness:.8}),jersey=new THREE.MeshStandardMaterial({color:p.color||'#2478e8',roughness:.7}),pants=new THREE.MeshStandardMaterial({color:0x17202c}),helmet=new THREE.MeshStandardMaterial({color:p.helmet||'#eeeeee',metalness:.25,roughness:.35}),visor=new THREE.MeshStandardMaterial({color:p.visor==='mirror'?0x8acfff:p.visor==='smoke'?0x263b4d:0xa8d9e5,metalness:.65,roughness:.2});
 function part(geo,mat,x,y,z){let m=new THREE.Mesh(geo,mat);m.position.set(x,y,z);m.castShadow=true;g.add(m);return m}
 part(new THREE.CapsuleGeometry(.38,.75,5,10),jersey,0,1.35,0);
 part(new THREE.SphereGeometry(.28,16,12),skin,0,2.1,0);
 part(new THREE.SphereGeometry(.42,18,12,0,Math.PI*2,0,Math.PI*.62),helmet,0,2.22,0);
 part(new THREE.BoxGeometry(.56,.12,.13),visor,0,2.13,-.31);
 for(let s of [-1,1]){part(new THREE.CapsuleGeometry(.13,.72,4,8),skin,s*.5,1.35,0);part(new THREE.CapsuleGeometry(.16,.75,4,8),pants,s*.2,.52,0)}
 let numSprite=document.createElement('canvas');numSprite.width=128;numSprite.height=64;let ctx=numSprite.getContext('2d');ctx.fillStyle='white';ctx.font='bold 44px Arial';ctx.textAlign='center';ctx.fillText(String(p.number||7),64,48);let tex=new THREE.CanvasTexture(numSprite);let sm=new THREE.Sprite(new THREE.SpriteMaterial({map:tex,transparent:true}));sm.position.set(0,1.45,-.4);sm.scale.set(.6,.3,1);g.add(sm);
 return g;
}
function renderState(){
 $('blueScore').textContent=state.score?.[0]||0;$('redScore').textContent=state.score?.[1]||0;
 $('players').textContent=Object.keys(state.players||{}).length+' / 6 PLAYERS';
 $('status').textContent=state.ball?.holder===myId?'BALL CARRIER — FIND THE END ZONE':'DEFEND / GET OPEN';
 for(let [id,p] of Object.entries(state.players||{})){if(!actors[id]){actors[id]=makePlayer(p);scene.add(actors[id])}actors[id].position.set(p.x,0,p.z);actors[id].rotation.y=p.yaw||0;actors[id].userData.team=p.team;}
 for(let id of Object.keys(actors)){if(!state.players[id]){scene.remove(actors[id]);delete actors[id]}}
 if(state.ball){if(state.ball.holder&&state.players[state.ball.holder]){let p=state.players[state.ball.holder];ballMesh.position.set(p.x+.35,1.5,p.z-.25)}else ballMesh.position.set(state.ball.x,1,state.ball.z)}
}
function animate(){
 requestAnimationFrame(animate);if(!renderer)return;let p=state.players?.[myId];
 if(p){
  let dx=(keys.KeyD?1:0)-(keys.KeyA?1:0),dz=(keys.KeyS?1:0)-(keys.KeyW?1:0),len=Math.hypot(dx,dz)||1,spd=keys.ShiftLeft?.19:.12;
  if(dx||dz){px=p.x+dx/len*spd;pz=p.z+dz/len*spd;yaw=Math.atan2(dx,dz);if(actors[myId])actors[myId].rotation.y=yaw}
  else{px=p.x;pz=p.z}
  let now=performance.now();if(now-lastSend>45){socket?.readyState===1&&socket.send(JSON.stringify({type:'move',x:px,z:pz,yaw}));lastSend=now}
  if(keys.Space&&p.hasBall){keys.Space=false;socket.send(JSON.stringify({type:'pass',vx:Math.sin(yaw)*9,vz:Math.cos(yaw)*9}));toast('PASS!')}
  if(keys.KeyE){keys.KeyE=false;socket.send(JSON.stringify({type:'tackle'}))}
  if(keys.KeyQ){keys.KeyQ=false;socket.send(JSON.stringify({type:'catch'}))}
  let target=new THREE.Vector3(p.x,0,p.z);camera.position.lerp(new THREE.Vector3(p.x+Math.sin(yaw)*2,9,p.z+13),.08);camera.lookAt(target.x,0,target.z-2);
 }
 renderer.render(scene,camera);
}
