document.addEventListener("click",function(e){const b=e.target.closest("[data-confirm]");if(b&&!confirm(b.dataset.confirm))e.preventDefault();});

/* Menu lateral no mobile: alterna a classe menu-open no body */
(function(){
  const toggle=document.querySelector("[data-menu-toggle]");
  function setMenu(open){document.body.classList.toggle("menu-open",open);if(toggle)toggle.setAttribute("aria-expanded",String(open));}
  document.addEventListener("click",function(e){
    if(e.target.closest("[data-menu-toggle]"))setMenu(!document.body.classList.contains("menu-open"));
    else if(e.target.closest("[data-menu-close], .sidebar nav a"))setMenu(false);
  });
  document.addEventListener("keydown",function(e){if(e.key==="Escape")setMenu(false);});
})();

/* Login: mostrar/ocultar senha, aviso de Caps Lock e estado de envio */
document.addEventListener("click",function(e){
  const b=e.target.closest("[data-pw-toggle]");if(!b)return;
  const input=document.getElementById(b.getAttribute("aria-controls"));if(!input)return;
  const show=input.type==="password";
  input.type=show?"text":"password";
  if(show)input.setAttribute("data-pw-visible","");else input.removeAttribute("data-pw-visible");
  b.setAttribute("aria-pressed",String(show));
  b.setAttribute("aria-label",show?"Ocultar senha":"Mostrar senha");
});
(function(){
  const form=document.querySelector("[data-login-form]");if(!form)return;
  const pw=form.querySelector("#id_password"),hint=form.querySelector("#caps-hint"),btn=form.querySelector("[data-login-submit]");
  function caps(e){if(hint&&e.getModifierState)hint.hidden=!e.getModifierState("CapsLock");}
  if(pw){pw.addEventListener("keydown",caps);pw.addEventListener("keyup",caps);pw.addEventListener("blur",function(){if(hint)hint.hidden=true;});}
  form.addEventListener("submit",function(){
    if(!btn)return;
    const label=btn.querySelector(".login-submit-label");
    btn.classList.add("is-loading");btn.setAttribute("aria-busy","true");if(label)label.textContent="Entrando…";
    setTimeout(function(){btn.disabled=true;},0);
  });
  window.addEventListener("pageshow",function(ev){
    if(!ev.persisted||!btn)return;
    const label=btn.querySelector(".login-submit-label");
    btn.disabled=false;btn.classList.remove("is-loading");btn.removeAttribute("aria-busy");if(label)label.textContent="Entrar";
  });
})();
