(() => {
    function updateOutput(range) {
        const output = document.querySelector(
            `[data-sampling-output="${range.id}"]`
        );
        if (output) output.textContent = range.value;
    }

    function initialize(root = document) {
        root.querySelectorAll("[data-sampling-range]").forEach((range) => {
            updateOutput(range);
            range.addEventListener("input", () => updateOutput(range));
        });
    }

    window.SamplingSliders = {initialize, updateOutput};

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", () => initialize());
    } else {
        initialize();
    }
})();
