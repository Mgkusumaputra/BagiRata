(() => {
  const upload = document.querySelector('form[enctype="multipart/form-data"]');
  if (upload) {
    const button = upload.querySelector('button[type="submit"]');
    upload.addEventListener("submit", () => {
      button.disabled = true;
    });
    window.addEventListener("pageshow", () => {
      button.disabled = false;
    });
  }

  document.querySelectorAll("[data-formset]").forEach((group) => {
    const prefix = group.dataset.formset;
    const rowContainer = group.querySelector("[data-rows]");
    const totalForms = group.querySelector('input[name$="-TOTAL_FORMS"]');
    const rows = () => Array.from(rowContainer.children);
    const min = Number(group.dataset.min || 0);
    const max = Number(group.dataset.max);

    function update() {
      rows().forEach((row, index) => {
        row.querySelectorAll("[name], [id], label[for]").forEach((element) => {
          for (const attribute of ["name", "id", "for"]) {
            const value = element.getAttribute(attribute);
            if (value)
              element.setAttribute(attribute, value.replace(new RegExp(`${prefix}-(?:\\d+|__prefix__)`), `${prefix}-${index}`));
          }
        });
      });
      totalForms.value = rows().length;
      group.querySelector("[data-add]").disabled = rows().length >= max;
      group.querySelectorAll("[data-remove]").forEach((button) => {
        button.disabled = rows().length <= min;
      });
    }

    group.addEventListener("click", (event) => {
      if (event.target.matches("[data-add]")) {
        if (rows().length >= max) return;
        const fragment = group.querySelector("template[data-empty-form]").content.cloneNode(true);
        const wrapper = document.createElement("fieldset");
        wrapper.dataset.row = "";
        const legend = document.createElement("legend");
        legend.textContent = prefix === "participants" ? "Participant" : "Item";
        wrapper.append(legend, fragment);
        const idField = wrapper.querySelector(`[name="${prefix}-__prefix__-id"]`);
        if (idField) idField.value = crypto.randomUUID();
        const remove = document.createElement("button");
        remove.type = "button";
        remove.dataset.remove = "";
        remove.textContent = prefix === "participants" ? "Remove participant" : "Remove item";
        wrapper.append(remove);
        rowContainer.append(wrapper);
        update();
      } else if (event.target.matches("[data-remove]") && rows().length > min) {
        event.target.closest("[data-row]").remove();
        update();
      }
    });

    update();
  });
})();
