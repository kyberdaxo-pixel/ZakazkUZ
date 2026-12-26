/* ==========================================================================
   Zakaz.uz — interaktiv skriptlar
   ========================================================================== */
(function () {
    "use strict";

    /* ------------------------------------------------------------------
       0. Yorug' / qorong'i rejim almashtirgichi
       ------------------------------------------------------------------ */
    const themeToggle = document.querySelector("[data-theme-toggle]");
    const themeIcon = document.querySelector("[data-theme-icon]");

    const paintThemeIcon = (theme) => {
        if (!themeIcon) return;
        themeIcon.classList.toggle("bi-moon-stars-fill", theme !== "dark");
        themeIcon.classList.toggle("bi-sun-fill", theme === "dark");
        if (themeToggle) {
            themeToggle.setAttribute(
                "aria-label",
                theme === "dark" ? "Yorug' rejimga o'tish" : "Qorong'i rejimga o'tish"
            );
            themeToggle.setAttribute(
                "title",
                theme === "dark" ? "Yorug' rejimga o'tish" : "Qorong'i rejimga o'tish"
            );
        }
    };

    const currentTheme = () =>
        document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";

    if (themeToggle) {
        paintThemeIcon(currentTheme());
        themeToggle.addEventListener("click", () => {
            const next = currentTheme() === "dark" ? "light" : "dark";
            document.documentElement.setAttribute("data-theme", next);
            try {
                localStorage.setItem("zakaz-theme", next);
            } catch (e) {
                /* maxfiy rejimda localStorage yozilmaydi */
            }
            paintThemeIcon(next);
        });
    }

    /* ------------------------------------------------------------------
       1. Navbar — skrollda soya
       ------------------------------------------------------------------ */
    const navbar = document.getElementById("mainNavbar");
    if (navbar) {
        const onScroll = () => {
            navbar.classList.toggle("navbar-scrolled", window.scrollY > 8);
        };
        onScroll();
        window.addEventListener("scroll", onScroll, { passive: true });
    }

    /* ------------------------------------------------------------------
       2. Toast xabarlarni avtomatik yopish
       ------------------------------------------------------------------ */
    const toasts = document.querySelectorAll("[data-toast]");
    toasts.forEach((toast, index) => {
        const remove = () => {
            if (!toast.isConnected) return;
            toast.classList.add("is-hiding");
            window.setTimeout(() => toast.remove(), 260);
        };

        const closeBtn = toast.querySelector("[data-toast-close]");
        if (closeBtn) closeBtn.addEventListener("click", remove);

        window.setTimeout(remove, 5200 + index * 350);
    });

    /* ------------------------------------------------------------------
       3. Parolni ko'rsatish / yashirish
       ------------------------------------------------------------------ */
    document.querySelectorAll("[data-password-toggle]").forEach((button) => {
        button.addEventListener("click", () => {
            const target = document.querySelector(button.dataset.passwordToggle);
            if (!target) return;
            const icon = button.querySelector("i");
            const show = target.type === "password";
            target.type = show ? "text" : "password";
            if (icon) {
                icon.classList.toggle("bi-eye", !show);
                icon.classList.toggle("bi-eye-slash", show);
            }
            button.setAttribute(
                "aria-label",
                show ? "Parolni yashirish" : "Parolni ko'rsatish"
            );
        });
    });

    /* ------------------------------------------------------------------
       4. Sahifaga kirganda paydo bo'ladigan elementlar
       ------------------------------------------------------------------ */
    const revealItems = document.querySelectorAll(".reveal");
    if ("IntersectionObserver" in window && revealItems.length) {
        const observer = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        entry.target.classList.add("visible");
                        observer.unobserve(entry.target);
                    }
                });
            },
            { threshold: 0.12, rootMargin: "0px 0px -40px 0px" }
        );
        revealItems.forEach((item) => observer.observe(item));
    } else {
        revealItems.forEach((item) => item.classList.add("visible"));
    }

    /* ------------------------------------------------------------------
       5. Statistika raqamlarini hisoblash animatsiyasi
       ------------------------------------------------------------------ */
    const counters = document.querySelectorAll("[data-counter]");
    if ("IntersectionObserver" in window && counters.length) {
        const animate = (el) => {
            const target = parseFloat(el.dataset.counter || "0");
            if (!Number.isFinite(target)) return;
            const suffix = el.dataset.suffix || "";
            const duration = 1100;
            const start = performance.now();

            const tick = (now) => {
                const progress = Math.min((now - start) / duration, 1);
                const eased = 1 - Math.pow(1 - progress, 3);
                const value = Math.round(target * eased);
                el.textContent = value.toLocaleString("ru-RU") + suffix;
                if (progress < 1) requestAnimationFrame(tick);
            };
            requestAnimationFrame(tick);
        };

        const counterObserver = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        animate(entry.target);
                        counterObserver.unobserve(entry.target);
                    }
                });
            },
            { threshold: 0.4 }
        );
        counters.forEach((el) => counterObserver.observe(el));
    }

    /* ------------------------------------------------------------------
       6. Chat oynasini pastga surish
       ------------------------------------------------------------------ */
    const chatBox = document.getElementById("chatBox");
    if (chatBox) {
        chatBox.scrollTop = chatBox.scrollHeight;
    }

    /* ------------------------------------------------------------------
       7. Tasdiqlash dialogi (qabul qilish, yakunlash va h.k.)
       ------------------------------------------------------------------ */
    document.querySelectorAll("form[data-confirm]").forEach((form) => {
        form.addEventListener("submit", (event) => {
            const message = form.dataset.confirm || "Davom etasizmi?";
            if (!window.confirm(message)) {
                event.preventDefault();
            }
        });
    });

    /* ------------------------------------------------------------------
       8. Faol sahifa havolasini belgilash (anchor bo'lmagan holatda)
       ------------------------------------------------------------------ */
    document.querySelectorAll(".main-nav-links .nav-link").forEach((link) => {
        if (link.getAttribute("href") === window.location.pathname) {
            link.classList.add("active");
        }
    });
})();
