// All page scripts live here, so the Content-Security-Policy can forbid inline scripts.
(function () {
  // forms with data-confirm ask before they are sent (delete buttons)
  document.addEventListener('submit', function (e) {
    var text = e.target.getAttribute('data-confirm');
    if (text && !window.confirm(text)) e.preventDefault();
  });

  // "new messages" bubble: hide it once the user has closed it for this number of messages
  var bubble = document.getElementById('msgBubble');
  if (bubble) {
    var n = +bubble.dataset.unread, key = 'msgBubbleSeen';
    try { if (+sessionStorage.getItem(key) >= n) bubble.hidden = true; } catch (e) {}
    document.getElementById('msgBubbleClose').addEventListener('click', function () {
      bubble.hidden = true;
      try { sessionStorage.setItem(key, n); } catch (e) {}
    });
  }

  // photo preview on the sell / edit page
  var photo = document.getElementById('photo');
  if (photo) {
    photo.addEventListener('change', function () {
      var img = document.getElementById('photoPreview'), f = this.files[0];
      if (!f) { img.hidden = true; return; }
      if (f.size > +photo.dataset.maxBytes) {
        alert(photo.dataset.tooBig); this.value = ''; img.hidden = true; return;
      }
      img.src = URL.createObjectURL(f); img.hidden = false;
    });
  }
})();
