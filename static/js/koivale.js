/* KOIVALE Client-Side Interactions */
document.addEventListener("DOMContentLoaded", function () {
  // 1. Floating rounded navbar on scroll
  const navWrap = document.getElementById("koiNavbarWrap");
  if (navWrap) {
    const updateNav = () => {
      if (window.scrollY > 32) {
        navWrap.classList.add("scrolled");
      } else {
        navWrap.classList.remove("scrolled");
      }
    };
    updateNav();
    window.addEventListener("scroll", updateNav, { passive: true });
  }

  // 2. Demo credential quick-fill on Login page
  document.querySelectorAll(".demo-cred-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const emailInput = document.getElementById("loginEmail");
      const passInput = document.getElementById("loginPassword");
      if (emailInput && passInput) {
        emailInput.value = btn.dataset.email || "";
        passInput.value = btn.dataset.password || "";
        emailInput.focus();
      }
    });
  });

  // 3. Confirmation prompt for forms marked data-confirm
  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (e) => {
      const msg = form.dataset.confirm || "Are you sure you want to proceed?";
      if (!window.confirm(msg)) {
        e.preventDefault();
      }
    });
  });

  // 4. Auto-populate batch available stock hint in Mortality form
  const mortalityBatch = document.getElementById("mortalityBatchSelect");
  const mortalityCount = document.getElementById("mortalityCountInput");
  const mortalityHint = document.getElementById("mortalityStockHint");
  if (mortalityBatch && mortalityCount && mortalityHint) {
    const syncMortalityMax = () => {
      const opt = mortalityBatch.options[mortalityBatch.selectedIndex];
      const available = opt ? parseInt(opt.dataset.stock || "0", 10) : 0;
      if (opt && opt.value) {
        mortalityCount.max = available;
        mortalityHint.textContent = `Available in selected batch: ${available.toLocaleString()} fish. Count must be between 1 and ${available.toLocaleString()}.`;
      } else {
        mortalityCount.removeAttribute("max");
        mortalityHint.textContent = "Select a batch to see available stock.";
      }
    };
    mortalityBatch.addEventListener("change", syncMortalityMax);
    syncMortalityMax();
  }

  // 5. Dynamic Enquiry Line Items Builder
  const enquiryContainer = document.getElementById("enquiryItemsContainer");
  const addEnquiryRowBtn = document.getElementById("addEnquiryRowBtn");
  const enquiryTemplate = document.getElementById("enquiryRowTemplate");

  if (enquiryContainer && addEnquiryRowBtn && enquiryTemplate) {
    const updateRemoveButtons = () => {
      const rows = enquiryContainer.querySelectorAll(".enquiry-item-row");
      rows.forEach((row) => {
        const rm = row.querySelector(".remove-item-row");
        if (rm) rm.disabled = rows.length <= 1;
      });
    };

    const bindRow = (row) => {
      const rm = row.querySelector(".remove-item-row");
      if (rm) {
        rm.addEventListener("click", () => {
          if (enquiryContainer.querySelectorAll(".enquiry-item-row").length > 1) {
            row.remove();
            updateRemoveButtons();
          }
        });
      }
    };

    enquiryContainer.querySelectorAll(".enquiry-item-row").forEach(bindRow);
    updateRemoveButtons();

    addEnquiryRowBtn.addEventListener("click", () => {
      const frag = enquiryTemplate.content.cloneNode(true);
      const newRow = frag.querySelector(".enquiry-item-row");
      bindRow(newRow);
      enquiryContainer.appendChild(frag);
      updateRemoveButtons();
    });
  }

  // 6. Dynamic Quotation Line Items & Live Preview Total (server always recalculates)
  const quotContainer = document.getElementById("quotationItemsContainer");
  const addQuotRowBtn = document.getElementById("addQuotRowBtn");
  const quotTemplate = document.getElementById("quotationRowTemplate");
  const grandTotalPreview = document.getElementById("quotationGrandTotalPreview");

  if (quotContainer && grandTotalPreview) {
    const symbol = grandTotalPreview.dataset.symbol || "Rs.";
    const fmt = (n) =>
      `${symbol} ${Number(n || 0).toLocaleString(undefined, {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })}`;

    const recalc = () => {
      let grand = 0;
      const rows = quotContainer.querySelectorAll(".quotation-item-row");
      rows.forEach((row) => {
        const qtyEl = row.querySelector(".quot-qty");
        const priceEl = row.querySelector(".quot-price");
        const lineEl = row.querySelector(".quot-line-total");
        const qty = parseInt((qtyEl && qtyEl.value) || "0", 10);
        const price = parseFloat((priceEl && priceEl.value) || "0");
        const line = (isNaN(qty) || qty < 0 ? 0 : qty) * (isNaN(price) || price < 0 ? 0 : price);
        grand += line;
        if (lineEl) lineEl.textContent = fmt(line);
        const rm = row.querySelector(".remove-quot-row");
        if (rm) rm.disabled = rows.length <= 1;
      });
      grandTotalPreview.textContent = fmt(grand);
    };

    const bindQuotRow = (row) => {
      const select = row.querySelector(".quot-species");
      const priceEl = row.querySelector(".quot-price");
      const qtyEl = row.querySelector(".quot-qty");
      const rm = row.querySelector(".remove-quot-row");

      if (select && priceEl) {
        select.addEventListener("change", () => {
          const opt = select.options[select.selectedIndex];
          if (opt && opt.dataset.price && (!priceEl.value || parseFloat(priceEl.value) === 0)) {
            priceEl.value = opt.dataset.price;
          }
          recalc();
        });
      }
      if (qtyEl) qtyEl.addEventListener("input", recalc);
      if (priceEl) priceEl.addEventListener("input", recalc);
      if (rm) {
        rm.addEventListener("click", () => {
          if (quotContainer.querySelectorAll(".quotation-item-row").length > 1) {
            row.remove();
            recalc();
          }
        });
      }
    };

    quotContainer.querySelectorAll(".quotation-item-row").forEach(bindQuotRow);
    recalc();

    if (addQuotRowBtn && quotTemplate) {
      addQuotRowBtn.addEventListener("click", () => {
        const frag = quotTemplate.content.cloneNode(true);
        const newRow = frag.querySelector(".quotation-item-row");
        bindQuotRow(newRow);
        quotContainer.appendChild(frag);
        recalc();
      });
    }
  }

  // 7. Stock adjustment modal populate
  const adjModal = document.getElementById("stockAdjustModal");
  if (adjModal) {
    adjModal.addEventListener("show.bs.modal", (event) => {
      const btn = event.relatedTarget;
      if (!btn) return;
      document.getElementById("adjBatchId").value = btn.dataset.batchId || "";
      document.getElementById("adjBatchLabel").textContent = `${btn.dataset.batchCode || ""} — ${btn.dataset.species || ""}`;
      document.getElementById("adjCurrentQty").textContent = Number(btn.dataset.currentQty || 0).toLocaleString();
      document.getElementById("adjQtyInput").value = "";
      document.getElementById("adjReasonInput").value = "";
    });
  }
});
