// Small progressive-enhancement helpers shared by every page.

document.addEventListener('click', (event) => {
  const opener = event.target.closest('[data-open-dialog]');
  if (opener) {
    document.getElementById(opener.dataset.openDialog)?.showModal();
    return;
  }

  const closer = event.target.closest('[data-close-dialog]');
  if (closer) {
    closer.closest('dialog')?.close();
    return;
  }

  const dismiss = event.target.closest('[data-dismiss]');
  if (dismiss) {
    dismiss.closest('[data-dismissible]')?.remove();
    return;
  }

  // A click on the dialog element itself lands on its backdrop.
  if (event.target instanceof HTMLDialogElement) {
    event.target.close();
  }
});

document.addEventListener('change', (event) => {
  const input = event.target.closest('[data-image-input]');
  if (!input) return;

  const preview = input.closest('form')?.querySelector('[data-image-preview]');
  const file = input.files?.[0];
  if (!preview || !file) return;

  preview.src = URL.createObjectURL(file);
  preview.hidden = false;
});
