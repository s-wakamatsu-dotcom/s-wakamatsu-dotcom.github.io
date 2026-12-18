// 求人ページの応募フォーム（kyoeicenter.co.jp）。送り先は data-endpoint（Googleのスクリプト）。
(function () {
  var f = document.querySelector('form.ofm');
  if (!f) return;
  var msg = f.querySelector('.omsg');
  var btn = f.querySelector('button[type=submit]');
  function show(t, ng) { msg.hidden = false; msg.textContent = t; msg.className = 'omsg' + (ng ? ' ng' : ''); }
  f.addEventListener('submit', function (ev) {
    ev.preventDefault();
    var d = f.dataset, v = function (n) { return (f.elements[n] && f.elements[n].value || '').trim(); };
    var phone = v('phone').replace(/[^0-9０-９+]/g, '').replace(/[０-９]/g, function (c) { return String.fromCharCode(c.charCodeAt(0) - 0xFEE0); });
    if (!v('name')) return show('お名前を入れてください。', true);
    if (phone.replace(/\D/g, '').length < 10) return show('電話番号を正しく入れてください（例：09012345678）。', true);
    btn.disabled = true; btn.textContent = '送信しています…';
    var body = {
      kind: 'job_apply', jobId: d.job, jobTitle: d.title, pref: d.pref, city: d.city, base: d.base, jobUrl: d.url,
      name: v('name'), phone: phone, age: v('age'), start: v('start'), note: v('note'), hp: v('hp'), src: window.KYOEI_SRC || ''
    };
    fetch(d.endpoint, { method: 'POST', body: JSON.stringify(body) })
      .then(function (r) { return r.json(); })
      .then(function (res) {
        if (res && res.ok) {
          f.querySelectorAll('label, button').forEach(function (x) { x.hidden = true; });
          show('ご応募ありがとうございます！担当者から順番にお電話かLINEでご連絡します。知らない番号からの着信にもご注意ください。');
          if (window.gtag) gtag('event', 'job_apply', { job_id: d.job, base: d.base });
        } else { throw new Error(res && res.error); }
      })
      .catch(function () {
        btn.disabled = false; btn.textContent = 'この求人に応募する';
        show('送信できませんでした。少し時間をおいてもう一度お試しいただくか、お電話でご連絡ください。', true);
      });
  });
})();
