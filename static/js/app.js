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
