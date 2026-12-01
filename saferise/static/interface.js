document.querySelectorAll('[data-show-password]').forEach((button) => {
  const input = button.previousElementSibling;
  button.hidden = false;
  button.addEventListener('click', () => {
    const showing = input.type === 'password';
    input.type = showing ? 'text' : 'password';
    button.textContent = showing ? 'Ocultar' : 'Mostrar';
  });
});

const copyInvitation = document.querySelector('[data-copy-invitation]');
if (copyInvitation && navigator.clipboard) {
  copyInvitation.hidden = false;
  copyInvitation.addEventListener('click', async () => {
    const code = document.querySelector('#invitation-code');
    const status = document.querySelector('[data-copy-status]');
    try {
      await navigator.clipboard.writeText(code.value);
      status.textContent = 'Código copiado.';
    } catch {
      code.select();
      status.textContent = 'Copia el código seleccionado.';
    }
  });
}

const form = document.querySelector('[data-questionnaire]');
if (form) {
  const questions = [...form.querySelectorAll('[data-question]')];
  if (questions.length > 1) {
    const previous = form.querySelector('[data-previous]');
    const next = form.querySelector('[data-next]');
    const submit = form.querySelector('[data-submit]');
    const progress = form.querySelector('[data-progress]');
    const currentLabel = progress.querySelector('[data-step-label]');
    const indicator = progress.querySelector('progress');
    let step = 0;

    function showStep(index, focus = false) {
      step = index;
      questions.forEach((question, position) => { question.hidden = position !== step; });
      previous.hidden = step === 0;
      next.hidden = step === questions.length - 1;
      submit.hidden = !next.hidden;
      indicator.value = step + 1;
      currentLabel.textContent = `Paso ${step + 1} de ${questions.length}`;
      indicator.setAttribute('aria-valuetext', currentLabel.textContent);
      if (focus) {
        const legend = questions[step].querySelector('legend');
        legend.tabIndex = -1;
        legend.focus();
      }
    }

    form.noValidate = true;
    progress.hidden = false;
    showStep(0);
    previous.addEventListener('click', () => showStep(step - 1, true));
    next.addEventListener('click', () => {
      const invalid = questions[step].querySelector('input:invalid');
      if (invalid) invalid.reportValidity();
      else showStep(step + 1, true);
    });
    form.addEventListener('submit', (event) => {
      const invalidStep = questions.findIndex((question) => question.querySelector('input:invalid'));
      if (invalidStep === -1) return;
      event.preventDefault();
      showStep(invalidStep);
      questions[invalidStep].querySelector('input:invalid').reportValidity();
    });
  }
}
