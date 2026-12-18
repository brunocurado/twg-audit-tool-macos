/* TWG Audit Tool — Liquid Glass refresh: pequenos ajustes de layout que o CSS sozinho não faz. */
(function () {
  'use strict';

  // O olho (mostrar password) é absoluto e o CSS antigo fixava-o em top:95px.
  // Agora o campo tem outra altura/posição: coloca-o centrado no input #password.
  function placeEye() {
    var eye = document.getElementById('login_eye');
    var pw = document.getElementById('password');
    if (!eye || !pw) return;
    var top = pw.offsetTop + (pw.offsetHeight - 20) / 2;
    eye.style.setProperty('top', top + 'px', 'important');
  }

  function schedule() {
    requestAnimationFrame(placeEye);
    setTimeout(placeEye, 80);
    setTimeout(placeEye, 300);
  }

  window.addEventListener('hashchange', schedule);
  window.addEventListener('resize', schedule);
  window.addEventListener('load', schedule);
  document.addEventListener('input', function (e) {
    if (e.target && e.target.id === 'password') schedule();
  }, true);
  document.addEventListener('DOMContentLoaded', schedule);
  setTimeout(schedule, 400);
})();
