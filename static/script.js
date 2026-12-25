const $ = id => document.getElementById(id);
const logo = document.querySelector('.brand');

// Move the same wordmark into its measured header position.
async function openSite() {
  try {
    if (!logo.animate || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    await Promise.race([document.fonts.ready, new Promise(done => setTimeout(done, 600))]);
    const box = logo.getBoundingClientRect();
    const x = (innerWidth - box.width) / 2 - box.left;
    const y = (innerHeight - box.height) / 2 - box.top;
    const scale = Math.min(2.4, innerWidth * .72 / box.width);
    const center = factor => 'translate(' + x + 'px,' + y + 'px) scale(' + scale * factor + ')';
    logo.style.visibility = 'visible';
    const flight = logo.animate([
      {transform:center(.42), opacity:0, offset:0, easing:'ease-out'},
      {transform:center(1.07), opacity:1, offset:.21},
      {transform:center(1), offset:.30},
      {transform:center(1), offset:.55, easing:'cubic-bezier(.65,0,.2,1)'},
      {transform:'translate(0,0) scale(1)', opacity:1}
    ], 2800);
    await new Promise(done => setTimeout(done, 1540));
    $('curtain').style.display = 'block';
    document.body.classList.remove('starting');
    $('curtain').animate([{opacity:1},{opacity:0}], {duration:1260,fill:'forwards'});
    document.querySelector('.copy').animate([
      {opacity:0,transform:'translateY(24px)'}, {opacity:1,transform:'none'}
    ], {duration:950,delay:430,fill:'backwards',easing:'ease-out'});
    await flight.finished;
  } finally {
    document.body.classList.remove('starting');
    logo.style.visibility = '';
    $('curtain').remove();
  }
}
openSite();

let catalog = {};
let data = {jobs:[],user:null};
async function api(path, payload) {
  const options = payload ? {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)
  } : {};
  const response = await fetch('/api/' + path, {...options,cache:'no-store'});
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'Request failed.');
  return result;
}
async function refresh() {
  data = await api('state');
  catalog = data.catalog;
  data.active = data.user?.id;
  $('adminLink').hidden = !data.user?.admin;
}
function report(error) {
  $('notice').textContent = error.message;
  $('notice').hidden = false;
  window.scrollTo(0,0);
}
const profile = () => data.user;
const money = n => '₹' + n.toLocaleString('en-IN');

const tomorrow = () => {
  const day = new Date();
  day.setDate(day.getDate()+1);
  return [day.getFullYear(),String(day.getMonth()+1).padStart(2,'0'),String(day.getDate()).padStart(2,'0')].join('-');
};
let category;
let previous;
let pendingRoute;
let message = '';

function menu(open) {
  $('links').classList.toggle('open',open);
  $('menu').setAttribute('aria-expanded',String(open));
  $('menu').textContent = open ? '×' : '☰';
}
$('menu').onclick = () => menu(!$('links').classList.contains('open'));
document.addEventListener('keydown', event => {
  if (event.key === 'Escape') menu(false);
});
document.querySelectorAll('a').forEach(link => {
  link.addEventListener('click', () => menu(false));
});

function account() {
  $('signIn').hidden = $('register').hidden = !!profile();
  $('logout').hidden = !profile();
  $('account').querySelector('p').textContent = profile()
    ? profile().name + ' · ' + profile().village
    : 'Sign in or create your Groww Farm account.';
}
async function authenticate(endpoint, payload) {
  try {
    await api(endpoint,payload);
    await refresh();
    $('signIn').reset();
    $('register').reset();
    const target = pendingRoute || 'bookings';
    pendingRoute = null;
    if (location.hash === '#' + target) route();
    else location.hash = target;
  } catch (error) { report(error); }
}
$('register').onsubmit = event => {
  event.preventDefault();
  authenticate('register',{name:$('farmer').value,village:$('place').value,
    email:$('email').value,password:$('password').value});
};
$('signIn').onsubmit = event => {
  event.preventDefault();
  authenticate('login',{email:$('loginEmail').value,password:$('loginPassword').value});
};
$('logout').onclick = async () => {
  try {
    await api('logout',{});
    await refresh();
    pendingRoute = null;
    $('records').replaceChildren();
    $('jobForm').reset();
    location.hash = 'home';
  } catch (error) { report(error); }
};

function estimate() {
  const item = catalog[category];
  const rate = item.rates[$('job').value];
  const crew = category === 'workers' ? Number($('crew').value) : 1;
  const total = rate * crew * Number($('quantity').value);
  $('price').textContent = $('quantity').validity.valid && $('crew').validity.valid ? money(total) : '—';
  $('rate').textContent = money(rate) + ' per ' + item.unit + (category === 'workers' ? ' per worker' : '');
  return total;
}
function planner(type,source) {
  category = type;
  previous = source;
  const item = catalog[type];
  $('jobForm').reset();
  $('jobTitle').textContent = item.title;
  $('job').replaceChildren();
  Object.keys(item.rates).forEach(name => $('job').add(new Option(name,name)));
  $('unit').textContent = type === 'services' ? 'Acres' : 'Hours';
  $('quantity').max = type === 'services' ? 500 : 24;
  $('crewLabel').hidden = $('crew').disabled = type !== 'workers';
  $('village').value = profile()?.village || '';
  $('day').value = tomorrow();
  $('jobError').textContent = '';
  $('resume').hidden = !source;
  $('job').disabled = $('quantity').readOnly = $('village').readOnly = !!source;
  if (source) {
    $('resume').textContent = 'Continue booking #' + source.id + ' for the remaining acreage.';
    $('job').value = source.name;
    $('quantity').value = source.quantity - source.done;
    $('village').value = source.village;
  }
  estimate();
}
$('jobForm').oninput = estimate;
$('jobForm').onsubmit = async event => {
  event.preventDefault();
  const start = $('day').value + 'T' + $('time').value;
  if (new Date(start + '+05:30') <= new Date()) {
    $('jobError').textContent = 'Choose a future date and time.';
    return;
  }
  if (!profile()) {
    pendingRoute = category;
    message = 'Create or select a profile to continue your booking.';
    location.hash = 'account';
    return;
  }
  const button = $('jobForm').querySelector('button');
  button.disabled = true;
  try {
    const created = await api('jobs',{category,start,name:$('job').value,
      village:$('village').value.trim(),quantity:Number($('quantity').value),
      crew:Number($('crew').value),source:previous?.id});
    await refresh();
    message = 'Booking #' + created.id + ' confirmed.';
    location.hash = 'bookings';
  } catch (error) {
    $('jobError').textContent = error.message;
  } finally {
    button.disabled = false;
  }
};

function element(parent,tag,text,className='') {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = className;
  parent.append(el);
  return el;
}
function records(admin) {
  $('historyTitle').textContent = admin ? 'Admin' : 'My bookings';
  const jobs = data.jobs.filter(job => admin || job.owner === data.active);
  $('stats').textContent = 
    jobs.length + ' bookings · ' + jobs.filter(job => job.status === 'Confirmed').length + ' active';
  $('records').replaceChildren();
  if (!jobs.length) element($('records'),'p','No bookings yet. Choose a service to get started.');
  for (const job of jobs.reverse()) {
    const card = element($('records'),'article','');
    const item = catalog[job.category];
    element(card,'p','#' + job.id + ' · ' + job.status + (job.source ? ' · From #' + job.source : ''),'status');
    element(card,'h3',job.name + ' · ' + money(job.cost));
    const stamp = new Date(job.start).toLocaleString('en-IN',{dateStyle:'medium',timeStyle:'short'});
    element(card,'p',job.farmer + ' · ' + job.village + ' · ' + stamp);
    element(card,'p',job.quantity + ' ' + item.unit + '(s)' + (job.category === 'workers' ? ' × ' + job.crew + ' workers' : ''));
    const tools = element(card,'div','','tools');
    function action(label,click) {
      element(tools,'button',label,'action dark').onclick = click;
    }
    async function update(status,done) {
      try {
        await api('jobs/' + job.id,{status,done});
        await refresh();
        records(admin);
      } catch (error) { report(error); }
    }
    if (job.status === 'Confirmed') {
      action('Cancel', () => {
        if (!confirm('Cancel booking #' + job.id + '?')) return;

        update('Cancelled');
      });
      if (admin) action('Mark complete', () => update('Completed'));
      if (job.category === 'services' && job.quantity > .5) {
        action('Report unfinished work', () => {
          const done = Number(prompt('How many acres were completed? Enter a positive amount in half-acre steps.'));
          if (!(done > 0 && done < job.quantity && Number.isInteger(done*2))) return;
          update('Interrupted',done);
        });
      }
    }
    if (job.done) {
      element(card,'p',job.done + ' acres completed. Cost covers completed work only.');
      if (job.followUp) element(card,'p','Remaining work moved to #' + job.followUp);
      else if (job.owner === data.active) action('Rebook ' + (job.quantity-job.done) + ' remaining acres', () => {
        location.hash = 'resume-' + job.id;
      });
    }
  }
}

function route() {
  let path = location.hash.slice(1) || 'home';
  if (path === 'admin' && !profile()?.admin) path = 'account';
  const source = data.jobs.find(job => path === 'resume-' + job.id &&
    job.owner === data.active && job.done && !job.followUp);
  let view = 'home';
  if (Object.hasOwn(catalog,path) || source) {
    view = 'book';
    if (!(pendingForm === path && profile())) planner(source ? 'services' : path,source);
    else {
      $('jobError').textContent = 'Review your details and confirm.';
      estimate();
    }
  } else if (path === 'account' || (path === 'bookings' && !profile())) {
    view = 'account';
    account();
  } else if (path === 'bookings' || path === 'admin') {
    view = 'history';
    records(path === 'admin');
  }
  pendingForm = pendingRoute;
  if (view !== 'account') pendingRoute = null;
  $('profileLink').textContent = profile() ? 'Profile' : 'Sign in';
  $('notice').textContent = message;
  $('notice').hidden = !message;
  message = '';
  document.querySelectorAll('.view').forEach(el => el.hidden = el.id !== view);
  document.querySelectorAll('nav a').forEach(a => a.toggleAttribute('aria-current',a.hash === '#' + path));
  if (path === 'choices') $('choices').scrollIntoView();
  else window.scrollTo({top:0,behavior:'instant'});
}
let pendingForm;
refresh().then(() => {
  window.addEventListener('hashchange',route);
  route();
}).catch(report);
