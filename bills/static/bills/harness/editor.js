(() => {
  // 1. Scan receipt upload feedback & image preview
  const upload = document.querySelector('form[enctype="multipart/form-data"]');
  if (upload) {
    const button = upload.querySelector('button[type="submit"]');
    const label = button?.querySelector("[data-btn-label]");
    const fileInput = upload.querySelector('input[type="file"]');
    const preview = document.getElementById("receipt-preview");

    if (fileInput && preview) {
      fileInput.addEventListener("change", () => {
        const file = fileInput.files?.[0];
        if (file && file.type.startsWith("image/")) {
          preview.src = URL.createObjectURL(file);
          preview.style.display = "block";
        } else {
          preview.style.display = "none";
        }
      });
    }

    upload.addEventListener("submit", () => {
      if (button) {
        button.disabled = true;
        button.classList.add("is-loading");
      }
      if (label) {
        label.textContent = "Memindai struk dengan AI...";
      }
    });

    window.addEventListener("pageshow", () => {
      if (button) {
        button.disabled = false;
        button.classList.remove("is-loading");
      }
      if (label) {
        label.textContent = "Scan Struk Sekarang";
      }
    });
  }

  // 2. Dynamic Django Formsets (Participants & Items)
  document.querySelectorAll("[data-formset]").forEach((group) => {
    const prefix = group.dataset.formset;
    const rowContainer = group.querySelector("[data-rows]");
    const totalForms = group.querySelector('input[name$="-TOTAL_FORMS"]');
    const rows = () => Array.from(rowContainer.children);
    const min = Number(group.dataset.min || 0);
    const max = Number(group.dataset.max);

    function update() {
      rows().forEach((row, index) => {
        const numBadge = row.querySelector("[data-row-num]");
        if (numBadge) numBadge.textContent = String(index + 1);

        row.querySelectorAll("[name], [id], label[for]").forEach((element) => {
          for (const attribute of ["name", "id", "for"]) {
            const value = element.getAttribute(attribute);
            if (value) {
              element.setAttribute(
                attribute,
                value.replace(new RegExp(`${prefix}-(?:\\d+|__prefix__)`), `${prefix}-${index}`)
              );
            }
          }
        });
      });

      totalForms.value = rows().length;
      const addBtn = group.querySelector("[data-add]");
      if (addBtn) addBtn.disabled = rows().length >= max;

      group.querySelectorAll("[data-remove]").forEach((button) => {
        button.disabled = rows().length <= min;
      });
    }

    group.addEventListener("click", (event) => {
      const addBtn = event.target.closest("[data-add]");
      const removeBtn = event.target.closest("[data-remove]");
      const selectAllBtn = event.target.closest("[data-select-all]");

      if (addBtn) {
        if (rows().length >= max) return;
        const template = group.querySelector("template[data-empty-form]");
        const fragment = template.content.cloneNode(true);
        const idField = fragment.querySelector(`[name="${prefix}-__prefix__-id"]`);
        if (idField) idField.value = crypto.randomUUID();
        rowContainer.append(fragment);
        update();
      } else if (removeBtn && rows().length > min) {
        removeBtn.closest("[data-row]").remove();
        update();
      } else if (selectAllBtn) {
        const row = selectAllBtn.closest("[data-row]");
        const checkboxes = Array.from(row.querySelectorAll('input[type="checkbox"]'));
        const allChecked = checkboxes.every((cb) => cb.checked);
        checkboxes.forEach((cb) => {
          cb.checked = !allChecked;
        });
      }
    });

    update();
  });
})();