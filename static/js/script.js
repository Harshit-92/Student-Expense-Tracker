document.addEventListener("DOMContentLoaded", () => {
    // Mobile navigation drawer toggle
    const navToggle = document.querySelector("[data-nav-toggle]");
    const navPanel = document.getElementById("primary-nav-panel");
    if (navToggle && navPanel) {
        navToggle.addEventListener("click", () => {
            const isOpen = navPanel.classList.toggle("is-open");
            navToggle.setAttribute("aria-expanded", String(isOpen));
        });
        document.addEventListener("click", (event) => {
            if (
                navPanel.classList.contains("is-open") &&
                !navPanel.contains(event.target) &&
                !navToggle.contains(event.target)
            ) {
                navPanel.classList.remove("is-open");
                navToggle.setAttribute("aria-expanded", "false");
            }
        });
    }

    // Password Show/Hide toggles
    document.querySelectorAll("[data-toggle-password]").forEach((button) => {
        button.addEventListener("click", () => {
            const targetId = button.getAttribute("data-toggle-password");
            const input = document.getElementById(targetId);
            if (!input) {
                return;
            }
            const isPassword = input.type === "password";
            input.type = isPassword ? "text" : "password";
            button.textContent = isPassword ? "Hide" : "Show";
            button.setAttribute(
                "aria-label",
                isPassword ? "Hide password" : "Show password"
            );
        });
    });

    // Confirmation prompts for delete forms
    document.querySelectorAll("form[data-confirm]").forEach((form) => {
        form.addEventListener("submit", (event) => {
            const message = form.getAttribute("data-confirm") || "Are you sure?";
            if (!window.confirm(message)) {
                event.preventDefault();
            }
        });
    });

    // Module 3: Dynamic person requirement & accounting hint on transaction form
    const typeSelect = document.getElementById("transaction_type");
    const personSelect = document.getElementById("person_id");
    const personStar = document.getElementById("person-required-star");
    const personOptional = document.getElementById("person-optional-tag");
    const accountingHint = document.getElementById("type-accounting-hint");

    const PERSON_REQUIRED_TYPES = new Set([
        "Money Given",
        "Money Received",
        "Loan Repayment Given",
        "Loan Repayment Received",
    ]);

    const updateTransactionTypeUI = () => {
        if (!typeSelect || !personSelect) {
            return;
        }
        const selected = typeSelect.value;
        const requiresPerson = PERSON_REQUIRED_TYPES.has(selected);

        personSelect.required = requiresPerson;
        if (personStar) {
            personStar.hidden = !requiresPerson;
        }
        if (personOptional) {
            personOptional.hidden = requiresPerson;
        }
        if (accountingHint) {
            if (requiresPerson) {
                accountingHint.textContent =
                    "Lending/borrowing entry — tracked under the selected person and excluded from ordinary Income/Expenses & budgets.";
            } else {
                accountingHint.textContent =
                    "Ordinary Income and Expense count toward spending and budgets. Person is optional.";
            }
        }
    };

    if (typeSelect && document.getElementById("transaction-form")) {
        typeSelect.addEventListener("change", updateTransactionTypeUI);
        updateTransactionTypeUI();
    }

    // Module 3: Quick-add person inline panel
    const openQuickBtn = document.getElementById("open-quick-add-person");
    const cancelQuickBtn = document.getElementById("cancel-quick-person");
    const saveQuickBtn = document.getElementById("save-quick-person");
    const quickBox = document.getElementById("quick-add-person-box");
    const quickName = document.getElementById("quick-person-name");
    const quickPhone = document.getElementById("quick-person-phone");
    const quickError = document.getElementById("quick-person-error");

    const showQuickError = (msg) => {
        if (!quickError) {
            return;
        }
        quickError.textContent = msg;
        quickError.hidden = !msg;
    };

    if (openQuickBtn && quickBox) {
        openQuickBtn.addEventListener("click", () => {
            quickBox.hidden = !quickBox.hidden;
            showQuickError("");
            if (!quickBox.hidden && quickName) {
                quickName.focus();
            }
        });
    }

    if (cancelQuickBtn && quickBox) {
        cancelQuickBtn.addEventListener("click", () => {
            quickBox.hidden = true;
            showQuickError("");
            if (quickName) quickName.value = "";
            if (quickPhone) quickPhone.value = "";
        });
    }

    if (saveQuickBtn && personSelect && quickBox) {
        saveQuickBtn.addEventListener("click", async () => {
            const name = (quickName?.value || "").trim();
            const phone = (quickPhone?.value || "").trim();
            const url = saveQuickBtn.getAttribute("data-url");

            if (!name) {
                showQuickError("Please enter the person's name.");
                return;
            }

            showQuickError("");
            saveQuickBtn.disabled = true;

            try {
                const response = await fetch(url, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ name, phone }),
                });
                const data = await response.json();

                if (!response.ok || !data.ok) {
                    showQuickError(data.error || "Could not add person.");
                    return;
                }

                const option = document.createElement("option");
                option.value = String(data.person_id);
                option.textContent = data.phone
                    ? `${data.name} (${data.phone})`
                    : data.name;
                personSelect.appendChild(option);
                personSelect.value = String(data.person_id);

                if (quickName) quickName.value = "";
                if (quickPhone) quickPhone.value = "";
                quickBox.hidden = true;
            } catch (_err) {
                showQuickError("Network error while adding person. Please try again.");
            } finally {
                saveQuickBtn.disabled = false;
            }
        });
    }
});
