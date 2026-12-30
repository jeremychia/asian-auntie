// delete-account page: enable the button once the phrase is typed
const confirmInput = document.getElementById('confirm-input');
const deleteBtn = document.getElementById('delete-btn');
confirmInput.addEventListener('input', () => {
  deleteBtn.disabled = confirmInput.value !== 'DELETE MY ACCOUNT';
});
