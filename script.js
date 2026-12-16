
const searchInput = document.getElementById("searchInput");

searchInput.addEventListener("input", function () {

    const searchValue = this.value.toLowerCase();

    const cards = document.querySelectorAll(".notice-card");

    cards.forEach(function (card) {

        const text = card.innerText.toLowerCase();

        card.style.display =
            text.includes(searchValue) ? "block" : "none";

    });

});

// MOBILE NAVIGATION
const mobileMenuBtn = document.getElementById("mobileMenuBtn");
const mainNav = document.getElementById("mainNav");

if (mobileMenuBtn && mainNav) {
    mobileMenuBtn.addEventListener("click", function () {
        const isOpen = mainNav.classList.toggle("active");

        mobileMenuBtn.textContent = isOpen ? "✕" : "☰";
        mobileMenuBtn.setAttribute("aria-expanded", isOpen);
    });

    mainNav.querySelectorAll("a").forEach(function (link) {
        link.addEventListener("click", function () {
            mainNav.classList.remove("active");
            mobileMenuBtn.textContent = "☰";
            mobileMenuBtn.setAttribute("aria-expanded", "false");
        });
    });
}
