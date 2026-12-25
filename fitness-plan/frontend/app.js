const $ = s => document.querySelector(s);
const all = s => document.querySelectorAll(s);
const types = {weight_loss:"Схуднення", muscle_gain:"Набір м’язової маси", health:"Підтримка здоров’я"};
const fields = ["weight_kg","neck_cm","chest_cm","waist_cm","hips_cm","fat_percent","fat_mass_kg","muscle_mass_kg"];
const labels = ["Вага","Шия","Груди","Талія","Стегна","Жир","Жирова маса","М’язова маса"];
const units = ["кг","см","см","см","см","%","кг","кг"];
const fmt = n => n.toLocaleString("uk-UA",{maximumFractionDigits:1});
const date = s => s.split("-").reverse().join(".");
const today = () => new Date().toLocaleDateString("sv-SE",{timeZone:"Europe/Kyiv"});
const delta = n => (n>0 ? "+" : "") + fmt(n);
let token = sessionStorage.token, items = [], registration = false, timer, pageId = 0;
const profile = $("#profile-form"), goal = $("#goal-form"), measure = $("#measure-form");
for (const el of all(".logo")) el.append($("#brand").content.cloneNode(true));

function element(tag,text,cls="") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = cls;
  return node;
}
function say(text,error=false) {
  const m = $("#message");
  (document.querySelector("dialog[open]") || document.body).prepend(m);
  m.hidden = !text;
  m.textContent = text;
  m.className = error ? "error" : "";
  clearTimeout(timer);
  timer = setTimeout(()=>m.hidden=true,5000);
}
const run = fn => async event => {
  try { await fn(event); }
  catch(e) { if(e.name !== "AbortError") say(e.message,true); }
};
async function api(method,path,data) {
  const session = token;
  const headers = {"Content-Type":"application/json"};
  if (session) headers.Authorization = "Bearer "+session;
  const response = await fetch("/api/"+path,{method,headers,body:JSON.stringify(data)});
  const result = await response.json().catch(()=>({}));
  if(session !== token) throw new DOMException("","AbortError");
  if(!response.ok) {
    if(response.status===401 && token) clearSession();
    if(response.status===429) throw Error("Забагато спроб. Спробуйте за хвилину");
    throw Error(result.error || "Сервіс тимчасово недоступний");
  }
  return result;
}
function clearSession() {
  pageId++;
  token = null;
  sessionStorage.removeItem("token");
  sessionStorage.removeItem("version");
  items = [];
  for(const d of all("dialog")) d.close();
  for(const f of all("form")) f.reset();
  goal.elements.id.value = "";
  for (const node of all("#stats,#goal-list,#email,#measure-table,#greeting,#chart,#difference,#from,#to")) node.replaceChildren();
  $("#app").hidden = true;
  $("#guest").hidden = false;
  mode(false);
}
function mode(register) {
  registration = register;
  $("#login").classList.toggle("active",!register);
  $("#register").classList.toggle("active",register);
  $("#welcome").textContent = register ? "Створити акаунт" : "З поверненням!";
  $("#enter").textContent = register ? "Зареєструватися →" : "Увійти →";
  $("#login-form").elements.password.autocomplete = register ? "new-password" : "current-password";
  say("");
}
$("#login").onclick = ()=>mode(false);
$("#register").onclick = ()=>mode(true);
function submit(form,numbers,action) {
  form.onsubmit = run(async event=>{
    event.preventDefault();
    const btn = event.submitter || form.querySelector("button:not([type])");
    if(btn.disabled) return;
    btn.disabled = true;
    try {
      const data = Object.fromEntries(new FormData(form));
      for(const key of numbers) data[key] = data[key] ? Number(data[key]) : null;
      await action(data);
    } finally { btn.disabled = false; }
  });
}
submit($("#login-form"),[],async data=>{
  if(registration) {
    await api("POST","auth/register",data);
    mode(false);
  }
  token = (await api("POST","auth/login",data)).token;
  sessionStorage.token = token;
  $("#login-form").reset();
  await show();
});
$("#logout").onclick = run(async()=>{
  await api("POST","auth/logout");
  clearSession();
});
function fill(form,data) {
  for(const key of Object.keys(data)) {
    const input = form.elements.namedItem(key);
    if(input && data[key]!=null) input.value = data[key];
  }
}
async function show(page) {
  const id = ++pageId;
  const user = await api("GET","auth/profile");
  if(id!==pageId) return;
  profile.reset();
  fill(profile,user);
  page ||= user.name ? "analytics" : "profile";
  $("#guest").hidden = true;
  $("#app").hidden = false;
  for(const s of all("section")) s.hidden = s.id!==page;
  for(const b of all("nav button")) b.classList.toggle("active",b.dataset.page===page);
  if(page==="profile") {
    $("#email").textContent = user.email;
    return;
  }
  $("#greeting").textContent = user.name ? "Мій прогрес" : "Мої показники";
  const history = await api("GET","analytics/measurements");
  if(id!==pageId) return;
  items = history.items;
  if(page==="analytics") {
    overview();
    const syncing = user.name && (!history.profile_ready || history.profile_version < Number(sessionStorage.version||0));
    $("#new-measure").disabled = Boolean(syncing);
    if(syncing) {
      say("Синхронізація профілю…");
      setTimeout(()=>{if(id===pageId) run(()=>show(page))();},2000);
    }
  } else {
    const goals = await api("GET","goals/goals");
    if(id===pageId) renderGoals(goals);
  }
}
for(const b of all("nav button")) b.onclick = run(()=>show(b.dataset.page));
submit(profile,["age","height_cm"],async data=>{
  const result = await api("PUT","auth/profile",data);
  sessionStorage.version = result.version;
  say("Профіль збережено");
  await show("analytics");
});
for(const b of all(".cancel")) b.onclick = ()=>b.closest("dialog").close();
$("#new-measure").onclick = ()=>{
  if(!profile.elements.name.value.trim()) return say("Спочатку заповніть профіль",true);
  measure.reset();
  measure.elements.measured_on.value = measure.elements.measured_on.max = today();
  $("#measure-dialog").showModal();
};
submit(measure,fields.slice(0,5),async data=>{
  await api("POST","analytics/measurements",data);
  $("#measure-dialog").close();
  say("Замір додано");
  await show("analytics");
});
function overview() {
  const last = items.at(-1);
  $("#stats").replaceChildren();
  for(const i of [0,5,7]) {
    const card = element("div","","stat"), key = fields[i], change = last?.change[key];
    card.append(element("p",labels[i]),element("strong",last?.[key]==null?"—":fmt(last[key])+" "+units[i]),
      element("span",change==null ? "Немає порівняння" : delta(change)+" "+(i===5?"в. п.":units[i])+" за замір"));
    $("#stats").append(card);
  }
  const table = $("#measure-table");
  table.replaceChildren();
  const head = table.insertRow();
  for(const label of ["Дата",...labels.map((x,i)=>x+", "+units[i])]) head.append(element("th",label));
  const options = [];
  for(const [i,m] of items.entries()) {
    const tr = table.insertRow(1);
    tr.insertCell().textContent = date(m.measured_on);
    for(const key of fields) tr.insertCell().textContent = m[key]==null?"—":fmt(m[key]);
    const duplicate = [items[i-1],items[i+1]].some(row=>row?.measured_on===m.measured_on);
    options.push(new Option(date(m.measured_on)+(duplicate?" №"+(i+1):""),i));
  }
  $("#period").hidden = items.length<2;
  $("#from").replaceChildren(...options);
  $("#to").replaceChildren(...options.map(o=>o.cloneNode(true)));
  $("#to").selectedIndex = items.length-1;
  compare();
}
function compare() {
  const chart = $("#chart"), caption = $("#difference");
  caption.textContent = "";
  chart.replaceChildren();
  if(items.length<2) {
    chart.append(element("p",items.length?"Додайте ще один замір для порівняння.":"Додайте перший замір, щоб відстежувати прогрес."));
    return;
  }
  const a = +$("#from").value, b = +$("#to").value;
  if(a>=b) {caption.textContent="Оберіть кінцевий замір після початкового.";return;}
  const rows = items.slice(a,b+1), weights = rows.map(r=>r.weight_kg);
  const low = Math.min(...weights)-0.5, high = Math.max(...weights)+0.5;
  const width = Math.max(270,chart.clientWidth);
  const points = weights.map((w,i)=>[32+i*(width-64)/(weights.length-1),25+120*(high-w)/(high-low)]);
  const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
  function add(tag,attrs,text="") {
    const node = document.createElementNS(svg.namespaceURI,tag);
    for(const k in attrs) node.setAttribute(k,attrs[k]);
    node.textContent=text;
    svg.append(node);
  }
  svg.setAttribute("viewBox","0 0 "+width+" 190");
  for(const y of [25,65,105,145]) add("line",{x1:0,x2:width,y1:y,y2:y,stroke:"#dfe9e1","stroke-dasharray":"4 4"});
  add("polygon",{points:points.join(" ")+" "+(width-32)+",153 32,153",fill:"#e2f3dd"});
  add("polyline",{points:points.join(" "),stroke:"#167361","stroke-width":3,fill:"none"});
  points.forEach(([x,y],i)=>{
    if(i && i!==points.length-1 && points.length>width/74) return;
    add("circle",{cx:x,cy:y,r:5,fill:"#136852",stroke:"white","stroke-width":2});
    const style={x,"text-anchor":"middle","font-size":13,fill:"#225347"};
    add("text",{...style,y:y-12},fmt(weights[i]));
    add("text",{...style,y:178},date(rows[i].measured_on).slice(0,5));
  });
  chart.append(svg);
  caption.textContent = fields.flatMap((key,i)=> items[a][key]==null || items[b][key]==null ? [] :
    [labels[i]+" "+delta(items[b][key]-items[a][key])+" "+(i===5?"в. п.":units[i])]).join(" · ");
}
$("#from").onchange = $("#to").onchange = compare;
window.onresize = ()=>{if(!$("#analytics").hidden) compare();};
function goalType() {
  const weight = goal.elements.type.value==="weight_loss";
  $("#start-label").hidden = !weight;
  goal.elements.start_value.disabled = !weight;
  goal.elements.start_value.required = goal.elements.target_value.required = weight;
  goal.elements.target_value.min = weight ? 25 : 0;
  goal.elements.target_value.max = weight ? 400 : 500;
  $("#target-label").textContent = weight?"Бажана вага, кг":"Цільове значення (необов’язково)";
}
goal.elements.type.onchange = goalType;
function edit(data={}) {
  goal.reset();
  goal.elements.id.value = "";
  fill(goal,{start_value:items.at(-1)?.weight_kg,...data});
  goal.elements.deadline.min = today();
  goalType();
  $("#goal-heading").textContent = data.id?"Редагувати ціль":"Нова ціль";
  $("#goal-dialog").showModal();
}
$("#new-goal").onclick = ()=>edit();
submit(goal,["target_value","start_value"],async ({id,...data})=>{
  await api(id?"PUT":"POST","goals/goals"+(id?"/"+id:""),data);
  $("#goal-dialog").close();
  await show("goals");
});
function renderGoals(goals) {
  const list = $("#goal-list");
  list.replaceChildren();
  if(!goals.length) list.append(element("p","Додайте першу ціль, щоб почати свій план."));
  for(const g of goals) {
    const card = element("article","","panel");
    card.append(element("small",types[g.type]+" · "+(g.term==="short"?"Короткострокова":"Довгострокова")),
      element("h2",g.title),element("p","До "+date(g.deadline)));
    if(g.start_value!=null) {
      const weight = items.at(-1)?.weight_kg;
      card.append(element("p","Початок "+fmt(g.start_value)+" кг → Ціль "+fmt(g.target_value)+" кг"));
      if(weight!=null) {
        const bar = element("progress","");
        bar.max = 100;
        bar.value = Math.max(0,Math.min(100,Math.round(100*(g.start_value-weight)/(g.start_value-g.target_value))));
        card.append(element("p","Остання вага "+fmt(weight)+" кг · "+bar.value+"%"),bar);
      } else card.append(element("p","Для оцінки прогресу додайте замір ваги."));
    } else if(g.target_value!=null) card.append(element("p","Цільове значення — "+fmt(g.target_value)));
    const modify = element("button","Змінити","light"), remove = element("button","Видалити","danger");
    modify.onclick = ()=>edit(g);
    remove.onclick = run(async()=>{
      if(!confirm("Видалити ціль «"+g.title+"»?")) return;
      await api("DELETE","goals/goals/"+g.id);
      await show("goals");
    });
    card.append(modify,remove);
    list.append(card);
  }
}
if(token) run(()=>show())();
