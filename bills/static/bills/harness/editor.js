(() => {
  const participantGroup = document.querySelector('[data-formset="participants"]');
  const itemGroup = document.querySelector('[data-formset="items"]');
  if (!participantGroup || !itemGroup) return;

  const management = (group) => group.querySelector('input[name$="-TOTAL_FORMS"]');
  const rows = (group) => Array.from(group.querySelector("[data-rows]").children);
  const rowInput = (row, field) => row.querySelector(`[name$="-${field}"]`);

  function reindex(group) {
    const prefix = group.dataset.formset;
    rows(group).forEach((row, index) => {
      row.querySelectorAll("[name], [id], label[for]").forEach((element) => {
        for (const attribute of ["name", "id", "for"]) {
          const value = element.getAttribute(attribute);
          if (value)
            element.setAttribute(attribute, value.replace(new RegExp(`${prefix}-(?:\\d+|__prefix__)`), `${prefix}-${index}`));
        }
      });
    });
    management(group).value = rows(group).length;
    group.querySelector("[data-add]").disabled = rows(group).length >= Number(group.dataset.max);
  }

  function participants() {
    return rows(participantGroup).map((row) => ({
      id: rowInput(row, "id").value,
      name: rowInput(row, "name").value,
    }));
  }

  function refreshChoices() {
    const people = participants().filter((person) => person.id);
    const payer = document.querySelector('[name="payer_id"]');
    if (payer) {
      const selected = payer.value;
      payer.replaceChildren(new Option("Choose payer", ""));
      people.forEach((person, index) => payer.add(new Option(person.name || `Participant ${index + 1}`, person.id)));
      payer.value = people.some((person) => person.id === selected) ? selected : "";
    }

    rows(itemGroup).forEach((row) => {
      const select = rowInput(row, "participant_ids");
      if (!select) return;
      const selected = new Set(Array.from(select.selectedOptions, (option) => option.value));
      select.replaceChildren();
      people.forEach((person, index) => {
        const option = new Option(person.name || `Participant ${index + 1}`, person.id);
        option.selected = selected.has(person.id);
        select.add(option);
      });
    });
  }

  function addRow(group) {
    const template = group.querySelector("template[data-empty-form]");
    const index = rows(group).length;
    if (index >= Number(group.dataset.max)) return;
    const fragment = template.content.cloneNode(true);
    const wrapper = document.createElement("fieldset");
    wrapper.dataset.row = "";
    const legend = document.createElement("legend");
    legend.textContent = group === participantGroup ? "Participant" : "Item";
    wrapper.append(legend, fragment);

    const idField = rowInput(wrapper, "id");
    if (idField) idField.value = crypto.randomUUID();
    const remove = document.createElement("button");
    remove.type = "button";
    remove.dataset.remove = "";
    remove.textContent = group === participantGroup ? "Remove participant" : "Remove item";
    wrapper.append(remove);
    group.querySelector("[data-rows]").append(wrapper);
    reindex(group);
    refreshChoices();
  }

  participantGroup.addEventListener("click", (event) => {
    if (event.target.matches("[data-add]")) addRow(participantGroup);
    if (event.target.matches("[data-remove]")) {
      event.target.closest("[data-row]").remove();
      reindex(participantGroup);
      refreshChoices();
    }
  });

  itemGroup.addEventListener("click", (event) => {
    if (event.target.matches("[data-add]")) addRow(itemGroup);
    if (event.target.matches("[data-remove]")) {
      event.target.closest("[data-row]").remove();
      reindex(itemGroup);
    }
  });

  participantGroup.addEventListener("input", (event) => {
    if (event.target.matches('[name$="-name"]')) refreshChoices();
  });
  participantGroup.querySelector("[data-add]").disabled = rows(participantGroup).length >= Number(participantGroup.dataset.max);
  itemGroup.querySelector("[data-add]").disabled = rows(itemGroup).length >= Number(itemGroup.dataset.max);
  refreshChoices();
})();
