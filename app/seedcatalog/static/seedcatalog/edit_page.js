$(function() {

    const error_msg = document.querySelector(".seed-catalog-container").getAttribute("data-error-msg");

    function hook_submit() {
        document.addEventListener("submit", async (e) => {
            const form = e.target;
            if (form.matches("form.remove-all-seeds")) {
                await handle_remove_all_seeds(e);
                return;
            }

            if (!form.matches("form.edit-seed"))
                return;

            const is_remove = form.matches("form.remove");
            e.preventDefault();

            const button = form.querySelector("button");
            button.disabled = true;
            try {
                const res = await fetch(form.action, {method: "POST", body: new FormData(form)});
                if (res.status !== 204)
                    throw new Error(`Status: ${res.status}`);

                const row = form.closest("tr");
                const neighbor = row.nextElementSibling || row.previousElementSibling;
                document.querySelector(
                    is_remove ? "tbody.available" : "tbody.included"
                ).append(row);
                neighbor?.querySelector("button").focus({preventScroll: true});
            } catch (e) {
                console.log(e);
                alert(`${error_msg}. ${e}`);
            } finally {
                button.disabled = false;
            }
        });
    }

    async function handle_remove_all_seeds(e) {
        const message = e.target.getAttribute("data-confirm");
        const do_it = window.confirm(message);
        if (!do_it) {
            e.preventDefault();
            e.stopPropagation();
        }
    }

    hook_submit();
    hook_confirm_link();
});