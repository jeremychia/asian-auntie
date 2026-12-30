// the item page: a thumbnail tap shows that photo in the large slot
document.addEventListener("click", (event) => {
  const thumb = event.target.closest(".id-photo-strip__thumb");
  if (!thumb) return;
  document.getElementById("id-hero-img").src = thumb.dataset.heroSrc;
  document
    .querySelectorAll(".id-photo-strip__thumb")
    .forEach((other) => other.classList.remove("id-photo-strip__thumb--active"));
  thumb.classList.add("id-photo-strip__thumb--active");
});
