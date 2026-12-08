/* Dashboard KPI peek pop-up (2026-12-08).
   Every KPI card on the Admin and Staff dashboards is a button carrying
   data-kpi-kind / data-kpi-bucket / data-kpi-title. Clicking one calls
   GET /dashboard/kpi-peek and lists that bucket's records in the body-level
   #kpi-peek-overlay, then the footer's green link opens the module already
   filtered to the same bucket. Server text is ALWAYS written with
   textContent; ES5 only, like every module script. */
(function () {
    "use strict";

    var overlay = document.getElementById("kpi-peek-overlay");
    if (!overlay) { return; }

    var titleEl = document.getElementById("kpi-peek-title");
    var subEl = document.getElementById("kpi-peek-sub");
    var bodyEl = document.getElementById("kpi-peek-body");
    var closeBtn = document.getElementById("kpi-peek-close");
    var goLink = document.getElementById("kpi-peek-go");
    var requestSeq = 0;

    function showOverlay() {
        overlay.className = "kpi-peek-overlay is-open";
        overlay.setAttribute("aria-hidden", "false");
    }

    function hideOverlay() {
        overlay.className = "kpi-peek-overlay";
        overlay.setAttribute("aria-hidden", "true");
        requestSeq += 1; // a late response must not repaint a closed box
    }

    function setState(text) {
        bodyEl.innerHTML = "";
        var box = document.createElement("div");
        box.className = "kpi-peek-state";
        box.textContent = text;
        bodyEl.appendChild(box);
    }

    function setGo(url, label) {
        if (url && label) {
            goLink.href = url;
            goLink.textContent = "Go to " + label;
            goLink.className = "btn-modal-save btn-confirm-go";
            goLink.style.display = "";
        } else {
            goLink.href = "#";
            goLink.style.display = "none";
        }
    }

    function renderTable(data) {
        var table = document.createElement("table");
        table.className = "kpi-peek-table";

        var thead = document.createElement("thead");
        var headRow = document.createElement("tr");
        var i;
        for (i = 0; i < data.columns.length; i += 1) {
            var th = document.createElement("th");
            th.textContent = data.columns[i];
            headRow.appendChild(th);
        }
        thead.appendChild(headRow);
        table.appendChild(thead);

        var tbody = document.createElement("tbody");
        var r;
        for (r = 0; r < data.rows.length; r += 1) {
            var tr = document.createElement("tr");
            var cells = data.rows[r];
            for (i = 0; i < cells.length; i += 1) {
                var td = document.createElement("td");
                td.textContent = cells[i];
                tr.appendChild(td);
            }
            tbody.appendChild(tr);
        }
        table.appendChild(tbody);
        return table;
    }

    function open(kind, bucket, title) {
        var seq = requestSeq + 1;
        requestSeq = seq;
        titleEl.textContent = title || "Records";
        subEl.textContent = "";
        setGo("", "");
        setState("Loading records…");
        showOverlay();

        var url = "/dashboard/kpi-peek?kind=" + encodeURIComponent(kind) +
            "&bucket=" + encodeURIComponent(bucket) +
            "&title=" + encodeURIComponent(title || "");
        fetch(url, { credentials: "same-origin" })
            .then(function (res) {
                return res.json().then(function (data) {
                    return { status: res.status, data: data };
                });
            })
            .then(function (out) {
                if (seq !== requestSeq) { return; }
                var data = out.data || {};
                if (data.ok !== true) {
                    if (out.status === 401) {
                        setState("Your session expired. Sign in again to view these records.");
                    } else {
                        setState(data.error || "Could not load these records.");
                    }
                    return;
                }
                titleEl.textContent = data.title || title || "Records";
                var sub = data.total + (data.total === 1 ? " record" : " records");
                if (data.truncated) {
                    sub += " — showing the first " + data.shown + ". Open the module for the full list.";
                }
                subEl.textContent = sub;
                if (!data.rows || !data.rows.length) {
                    setState("No records in this group yet.");
                } else {
                    bodyEl.innerHTML = "";
                    bodyEl.appendChild(renderTable(data));
                }
                setGo(data.module_url, data.module_label);
            })
            .catch(function () {
                if (seq !== requestSeq) { return; }
                setState("Could not load these records. Check the connection and try again.");
            });
    }

    function onCardClick(ev) {
        var btn = ev.currentTarget;
        open(btn.getAttribute("data-kpi-kind"),
            btn.getAttribute("data-kpi-bucket"),
            btn.getAttribute("data-kpi-title"));
    }

    var cards = document.querySelectorAll("[data-kpi-kind]");
    var i;
    for (i = 0; i < cards.length; i += 1) {
        cards[i].addEventListener("click", onCardClick);
    }

    closeBtn.addEventListener("click", hideOverlay);
    overlay.addEventListener("click", function (ev) {
        if (ev.target === overlay) { hideOverlay(); }
    });
    document.addEventListener("keydown", function (ev) {
        if (ev.key === "Escape" && overlay.className.indexOf("is-open") !== -1) {
            hideOverlay();
        }
    });
})();
