/**
 * Frontend logic for the CleanOps demo.
 *
 * Handles API communication, schedule visualization,
 * absence reporting and schedule proposal management.
 *
 * Scheduling and optimization are performed by the backend.
 * The user interface is presented in Finnish.
 */

// Application state
let activeProposal = null;
let busy = false;
let scheduleView = "proposed";

const $ = id => document.getElementById(id);

// Timeline configuration
const START_HOUR = 8;
const END_HOUR = 17;
const TOTAL_MINUTES = (END_HOUR - START_HOUR) * 60;


// API and UI utilities

/**
 * Escape dynamic text before inserting it into HTML.
 */
function escapeHtml(value) {
    return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");
}


async function api(url, method = "GET", body = null) {
    const options = { method };

    if (body !== null) {
        options.headers = {
            "Content-Type": "application/json"
        };

        options.body = JSON.stringify(body);
    }

    const response = await fetch(url, options);
    const data = await response.json();

    if (!response.ok) {
        throw new Error(
            typeof data.detail === "string"
                ? data.detail
                : "Pyyntö epäonnistui."
        );
    }

    return data;
}


function notify(message, error = false) {
    const notification = $("notification");

    notification.textContent = message;
    notification.classList.toggle("error", error);
    notification.hidden = false;
}


/**
 * Disable relevant UI controls during asynchronous operations
 * to prevent conflicting or duplicate actions.
 */
function setBusy(value) {
    busy = value;

    $("date-select").disabled = value;
    $("reset-button").disabled = value;
    $("generate-button").disabled =
        value || activeProposal !== null;

    $("accept-button").disabled = value;
    $("reject-button").disabled = value;
    $("original-view-button").disabled = value;
    $("proposed-view-button").disabled = value;

    document.querySelectorAll(
        "#absence-options input"
    ).forEach(input => {
        input.disabled = value || activeProposal !== null;
    });
}


// Date, time and positioning helpers
function formatDate(value) {
    return new Date(value + "T12:00:00")
        .toLocaleDateString("fi-FI", {
            weekday: "long",
            day: "numeric",
            month: "numeric",
            year: "numeric"
        });
}


function minutes(value) {
    const [hours, mins] = value.split(":").map(Number);

    return hours * 60 + mins;
}


function clock(value) {
    return value.slice(0, 5);
}

function minutesToClock(value) {
    const hours = Math.floor(value / 60);
    const mins = value % 60;

    return (
        String(hours).padStart(2, "0") +
        ":" +
        String(mins).padStart(2, "0")
    );
}


function endTime(visit) {
    return minutesToClock(
        minutes(visit.start_time) + visit.duration_minutes
    );
}


/**
 * Convert a start time and duration in minutes into
 * percentage-based positions on the daily timeline.
 */
function position(start, duration) {
    return {
        left: (start - START_HOUR * 60)
            / TOTAL_MINUTES * 100,

        width: duration / TOTAL_MINUTES * 100
    };
}


// Employee display helpers
function employeeName(id) {
    if (id === null || id === undefined) {
        return "Ei tekijää";
    }

    return schedule.employees.find(
        employee => employee.id === id
    )?.name ?? "Tuntematon";
}


function transportLabel(mode) {
    return mode === "car"
        ? "Auto"
        : "Julkinen liikenne";
}


// Schedule preview helpers

/**
 * Determine whether the proposed schedule is currently displayed
 * instead of the accepted schedule.
 */
function isProposedView() {
    return activeProposal !== null
        && scheduleView === "proposed";
}


function displayedAssignment(visit) {
    if (isProposedView()) {
        return activeProposal.proposal.assignments[visit.id];
    }

    return visit.assigned_employee_id;
}

function displayedTimelineBlocks() {
    if (isProposedView()) {
        return activeProposal.timeline_blocks ?? [];
    }

    return schedule.timeline_blocks ?? [];
}

function renderTimelineBlocks(track, employee) {
    const blocks = displayedTimelineBlocks().filter(
        block => block.employee_id === employee.id
    );

    for (const block of blocks) {
        const element = document.createElement("div");

        const isTravel = block.type === "travel";

        element.className = isTravel
            ? "travel-block"
            : "lunch-block";

        const start = minutes(block.start_time);
        const end = start + block.duration_minutes;

        const pos = position(
            start,
            block.duration_minutes
        );

        element.style.left = `${pos.left}%`;
        element.style.width = `${pos.width}%`;

        element.textContent = String(block.duration_minutes);

        const label = isTravel
            ? `Siirtymä (${transportLabel(employee.transport_mode)})`
            : "Ruokatauko";

        element.title =
            `${label}\n` +
            `${minutesToClock(start)}–${minutesToClock(end)}\n` +
            `${block.duration_minutes} min`;

        element.setAttribute(
            "aria-label",
            element.title
        );

        track.appendChild(element);
    }
}


function displayedAbsences() {
    return isProposedView()
        ? activeProposal.proposal.absent_employee_ids
        : schedule.absent_employee_ids;
}


// Schedule and employee rendering
function renderStats() {
    const absences = displayedAbsences();

    $("total-visits").textContent =
        schedule.total_visits;

    $("working-employees").textContent =
        schedule.employees.filter(
            employee =>
                employee.status !== "day_off"
                && !absences.includes(employee.id)
        ).length;

    $("absent-employees").textContent =
        absences.length;

    $("uncovered-visits").textContent =
        schedule.visits.filter(
            item => displayedAssignment(item.visit) === null
        ).length;

    for (const id of ["absent-employees", "uncovered-visits"]) {
        const element = $(id);

        element.closest(".stat").classList.toggle(
            "stat-alert",
            Number(element.textContent) > 0
        );
    }
}


/**
 * Render employee shifts, cleaning visits, absences,
 * travel times and lunch breaks on the daily timeline.
 *
 * Changed visit assignments are highlighted in proposal view.
 */
function renderTimeline() {
    const container = $("schedule");
    const absences = displayedAbsences();

    container.innerHTML = "";

    const header = document.createElement("div");
    header.className = "timeline-row timeline-header";

    const label = document.createElement("div");
    label.className = "employee-label";
    label.textContent = "Työntekijä";

    const hours = document.createElement("div");
    hours.className = "timeline-track";

    // Build the hourly timeline header.
    for (let hour = START_HOUR; hour <= END_HOUR; hour++) {
        const marker = document.createElement("span");

        marker.className = "hour-label";
        marker.textContent = `${hour}:00`;

        marker.style.left =
            `${(hour - START_HOUR) / (END_HOUR - START_HOUR) * 100}%`;

        if (hour === END_HOUR) {
            marker.style.transform = "translateX(-100%)";
        }

        hours.appendChild(marker);
    }

    header.append(label, hours);
    container.appendChild(header);

    // Create a timeline row for each employee.
    for (const employee of schedule.employees) {
        const row = document.createElement("div");
        row.className = "timeline-row";

        const employeeLabel = document.createElement("div");
        employeeLabel.className = "employee-label";

        const name = document.createElement("strong");
        name.textContent = employee.name;

        const info = document.createElement("small");

        const roles = [
            transportLabel(employee.transport_mode)
        ];

        if (employee.is_floater) {
            roles.push("Varahenkilö");
        }

        if (employee.qualified_for_complex_sites) {
            roles.push("Vaativat kohteet");
        }

        info.textContent = roles.join(" · ");

        employeeLabel.append(name, info);

        if (
            employee.status === "available"
            && !activeProposal
        ) {
            const absenceButton = document.createElement("button");

            absenceButton.className = "absence-button";
            absenceButton.textContent = "+ Ilmoita poissaolo";

            absenceButton.addEventListener("click", () => {
                if (busy || activeProposal) {
                    return;
                }

                const checkbox = document.querySelector(
                    `#absence-options input[value="${employee.id}"]`
                );

                if (checkbox) {
                    checkbox.checked = true;
                    generateProposal();
                }
            });

            employeeLabel.appendChild(absenceButton);
        }

        const track = document.createElement("div");
        track.className = "timeline-track";

        row.append(employeeLabel, track);

        if (employee.status === "day_off") {
            const dayOff = document.createElement("div");

            dayOff.className = "day-off";
            dayOff.textContent = "Vapaapäivä";

            track.appendChild(dayOff);
            container.appendChild(row);
            continue;
        }

        const shiftStart = minutes(employee.shift_start);
        const shiftEnd = minutes(employee.shift_end);

        const shiftPosition = position(
            shiftStart,
            shiftEnd - shiftStart
        );

        const shift = document.createElement("div");
        shift.className = "shift-block";

        shift.style.left = `${shiftPosition.left}%`;
        shift.style.width = `${shiftPosition.width}%`;

        shift.title =
            `Työvuoro ${clock(employee.shift_start)}`
            + `–${clock(employee.shift_end)}`;

        if (absences.includes(employee.id)) {
            shift.classList.add("absent-block");
            shift.textContent = "Poissa";
        }

        track.appendChild(shift);

        renderTimelineBlocks(track, employee);

        if (!absences.includes(employee.id)) {
            const assignedVisits = schedule.visits.filter(
                item =>
                    displayedAssignment(item.visit)
                    === employee.id
            );

            for (const item of assignedVisits) {
                const { visit, site } = item;

                const visitPosition = position(
                    minutes(visit.start_time),
                    visit.duration_minutes
                );

                const block = document.createElement("button");
                block.className = "visit-block";

                if (
                    isProposedView()
                    && displayedAssignment(visit)
                        !== visit.assigned_employee_id
                ) {
                    block.classList.add("changed");
                }

                block.style.left =
                    `${visitPosition.left}%`;

                block.style.width =
                    `${visitPosition.width}%`;

                block.innerHTML = `
                    ${escapeHtml(site.customer_name)}
                    <small>
                        ${clock(visit.start_time)}
                        –${endTime(visit)}
                        · ${escapeHtml(site.district)}
                    </small>
                `;

                block.title =
                    `${site.customer_name} – ${site.district}`;

                block.addEventListener("click", () => {
                    showSiteDetails(item);
                });

                track.appendChild(block);
            }
        }

        container.appendChild(row);
    }
}


function renderAbsenceOptions() {
    const container = $("absence-options");

    container.innerHTML = "";

    const availableEmployees = schedule.employees.filter(
        employee => employee.status === "available"
    );

    for (const employee of availableEmployees) {
        const label = document.createElement("label");
        label.className = "employee-option";

        const input = document.createElement("input");

        input.type = "checkbox";
        input.value = employee.id;

        input.checked = Boolean(
            activeProposal?.proposal.absent_employee_ids
                .includes(employee.id)
        );

        input.disabled = busy || activeProposal !== null;

        label.append(
            input,
            document.createTextNode(employee.name)
        );

        container.appendChild(label);
    }

    if (availableEmployees.length === 0) {
        container.textContent =
            "Ei valittavissa olevia työntekijöitä.";
    }
}


// Proposal details and uncovered visits
function translateReason(reason) {
    const translations = {
        "Original employee is absent.":
            "Alkuperäinen työntekijä on poissa.",

        "Employee is familiar with the site.":
            "Työntekijä tuntee kohteen entuudestaan.",

        "Employee is qualified for complex sites.":
            "Työntekijällä on valmiudet vaativiin kohteisiin.",

        "A floater is assigned to cover the visit.":
            "Kohteeseen osoitetaan varahenkilö.",

        "Assignment satisfies working hours, eligibility and travel constraints.":
            "Työaika-, soveltuvuus- ja siirtymärajoitteet täyttyvät.",

        "Visit could not be covered in the optimized schedule. Contact the customer to arrange a new appointment.":
            "Kohteelle ei löytynyt tekijää. Sovi asiakkaan kanssa uusi aika."
    };

    const match = reason.match(
        /Visit has been rescheduled (\d+) time\(s\) within the last 30 days\./
    );

    if (match) {
        return `Kohdetta on siirretty ${match[1]} kertaa viimeisen 30 päivän aikana.`;
    }

    return translations[reason] ?? reason;
}


function renderProposal() {
    const panel = $("proposal-panel");

    panel.hidden = activeProposal === null;

    if (!activeProposal) {
        return;
    }

    const proposal = activeProposal.proposal;

    $("proposal-summary").innerHTML = `
        <strong>Hoidettavat kohteet:</strong>
        ${proposal.covered_visits}/${proposal.total_visits}
        <br>
        <strong>Muuttuneet kohteet:</strong>
        ${proposal.changed_visits}
        <br>
        <strong>Ilman tekijää:</strong>
        ${proposal.uncovered_visits}
    `;

    const container = $("proposal-changes");
    container.innerHTML = "";

    for (const change of proposal.changes) {
        const item = schedule.visits.find(
            entry => entry.visit.id === change.visit_id
        );

        const element = document.createElement("article");
        element.className = "change-item";

        element.innerHTML = `
            <h3>
                ${escapeHtml(item.site.customer_name)}
                · ${escapeHtml(item.site.district)}
            </h3>

            <p class="muted">
                ${clock(item.visit.start_time)}
                –${endTime(item.visit)}
            </p>

            <p class="assignment-change">
                ${escapeHtml(
                    change.original_employee_name ?? "Ei tekijää"
                )}
                →
                ${escapeHtml(
                    change.proposed_employee_name ?? "Ei tekijää"
                )}
            </p>

            <ul>
                ${change.reasons.map(reason =>
                    `<li>${escapeHtml(translateReason(reason))}</li>`
                ).join("")}
            </ul>
        `;

        container.appendChild(element);
    }
}


function renderUncoveredVisits() {
    const uncovered = schedule.visits.filter(
        item => displayedAssignment(item.visit) === null
    );

    $("uncovered-panel").hidden =
        uncovered.length === 0;

    const container = $("uncovered-list");
    container.innerHTML = "";

    for (const item of uncovered) {
        const element = document.createElement("article");
        element.className = "change-item";

        element.innerHTML = `
            <h3>${escapeHtml(item.site.customer_name)}</h3>
            <p>
                ${escapeHtml(item.site.district)}
                · ${clock(item.visit.start_time)}
                –${endTime(item.visit)}
            </p>
        `;

        const button = document.createElement("button");

        button.className = "secondary";
        button.textContent = "Avaa kohteen tiedot";

        button.addEventListener("click", () => {
            showSiteDetails(item);
        });

        element.appendChild(button);
        container.appendChild(element);
    }
}


// Site details and translations
const detailTranslations = {
    "Clean shower walls carefully.":
        "Puhdista suihkuseinät huolellisesti.",
    "Remove dust from skirting boards.":
        "Pyyhi pölyt jalkalistoista.",
    "Pay special attention to kitchen surfaces.":
        "Kiinnitä erityistä huomiota keittiön pintoihin.",
    "Clean mirrors without leaving streaks.":
        "Puhdista peilit raidattomiksi.",
    "Vacuum underneath the sofa.":
        "Imuroi sohvan alta.",
    "Use customer-provided cleaning products.":
        "Käytä asiakkaan omia puhdistusaineita.",
    "Remove limescale from bathroom fixtures.":
        "Poista kalkkisaostumat kylpyhuoneen vesikalusteista.",
    "Do not move fragile decorative items.":
        "Älä siirrä helposti särkyviä koriste-esineitä.",
    "Customer was very happy with the previous visit.":
        "Asiakas oli erittäin tyytyväinen edelliseen käyntiin.",
    "Customer requested more thorough vacuuming.":
        "Asiakas toivoi huolellisempaa imurointia.",
    "Pay additional attention to bathroom surfaces.":
        "Kiinnitä enemmän huomiota kylpyhuoneen pintoihin.",
    "Customer appreciated the careful kitchen cleaning.":
        "Asiakas arvosti huolellista keittiön siivousta.",
    "There is a dog in the apartment.":
        "Asunnossa on koira.",
    "Sensitive wooden floor.":
        "Herkkä puulattia.",
    "Cleaning equipment is stored in the utility room.":
        "Siivousvälineet ovat kodinhoitohuoneessa.",
    "Customer may be working from home.":
        "Asiakas saattaa työskennellä kotona.",
    "Use a separate cloth for delicate surfaces.":
        "Käytä herkille pinnoille erillistä liinaa.",
    "Key available at the office.":
        "Avain saatavilla toimistolta.",
    "Customer opens the door.":
        "Asiakas avaa oven.",
    "Key available in the key cabinet.":
        "Avain saatavilla avainkaapista."
};


function translateDetail(value) {
    return detailTranslations[value] ?? value;
}


function detailList(values) {
    if (!values?.length) {
        return "<p class='muted'>Ei merkintöjä.</p>";
    }

    return `
        <ul>
            ${values.map(value =>
                `<li>${escapeHtml(translateDetail(value))}</li>`
            ).join("")}
        </ul>
    `;
}


function showSiteDetails(item) {
    const { visit, site } = item;

    const familiarNames = site.familiar_employee_ids.map(
        employeeName
    );

    $("site-details").innerHTML = `
        <h2>${escapeHtml(site.customer_name)}</h2>

        <p class="muted">
            ${escapeHtml(site.district)}
            · ${site.area_sqm} m²
        </p>

        <div class="detail-section">
            <strong>Ajankohta:</strong>
            ${clock(visit.start_time)}–${endTime(visit)}
            <br>

            <strong>Kesto:</strong>
            ${visit.duration_minutes} min
            <br>

            <strong>Työntekijä:</strong>
            ${escapeHtml(
                employeeName(displayedAssignment(visit))
            )}
            <br>

            <strong>Vakituinen työntekijä:</strong>
            ${escapeHtml(
                site.regular_employee_id === null
                    ? "Ei vakituista työntekijää"
                    : employeeName(site.regular_employee_id)
            )}
            <br>

            <strong>Siivoustiheys:</strong>
            ${site.cleanings_per_month === null
                ? "Kertaluonteinen"
                : `${site.cleanings_per_month} kertaa kuukaudessa`}
            <br>

            <strong>Vaativa kohde:</strong>
            ${site.is_complex ? "Kyllä" : "Ei"}
            <br>

            <strong>Kohteen tuntevat työntekijät:</strong>
            ${escapeHtml(
                familiarNames.join(", ") || "Ei merkintöjä"
            )}
        </div>

        <div class="detail-section">
            <h3>Kulkuohjeet</h3>
            ${escapeHtml(
                translateDetail(site.access_instructions)
            )}
        </div>

        <div class="detail-section">
            <h3>Erityisohjeet</h3>
            ${detailList(site.special_instructions)}
        </div>

        <div class="detail-section">
            <h3>Asiakaspalautteet</h3>
            ${detailList(site.customer_feedback)}
        </div>

        <div class="detail-section">
            <h3>Työntekijöiden muistiinpanot</h3>
            ${detailList(site.employee_notes)}
        </div>

        <div class="detail-section">
            <h3>Aikaisemmat siirrot</h3>
            ${detailList(
                site.reschedule_history.map(formatDate)
            )}
        </div>
    `;

    $("site-dialog").showModal();
}


// View management and rendering
function renderScheduleView() {
    const hasProposal = activeProposal !== null;
    const proposed = isProposedView();

    $("preview-banner").hidden = !hasProposal;

    if (!hasProposal) {
        return;
    }

    $("original-view-button").classList.toggle(
        "active", !proposed
    );

    $("proposed-view-button").classList.toggle(
        "active", proposed
    );

    $("original-view-button").setAttribute(
        "aria-pressed", String(!proposed)
    );

    $("proposed-view-button").setAttribute(
        "aria-pressed", String(proposed)
    );

    $("preview-description").textContent = proposed
        ? "Tarkastelet optimoinnin ehdottamaa aikataulua. Muutoksia ei ole vielä tallennettu."
        : "Tarkastelet alkuperäistä aikataulua. Muutosehdotus odottaa edelleen hyväksyntää.";
}

function render() {
    renderScheduleView();
    renderStats();
    renderTimeline();
    renderAbsenceOptions();
    renderProposal();
    renderUncoveredVisits();

    setBusy(busy);
}

// Schedule loading and proposal actions
async function loadSchedule() {
    localStorage.setItem(
        "cleanops_selected_date",
        $("date-select").value
    );
    const selectedDate = $("date-select").value;

    const result = await api(
        `/api/schedule?selected_date=${selectedDate}`
    );

    schedule = result;
    activeProposal = null;
    scheduleView = "proposed";

    render();
}


/**
 * Request an optimized schedule proposal for selected absences
 * and display it for supervisor review.
 *
 * The current schedule remains unchanged until acceptance.
 */
async function generateProposal() {
    if (busy || activeProposal) {
        return;
    }

    const absentIds = Array.from(
        document.querySelectorAll(
            "#absence-options input:checked"
        )
    ).map(input => Number(input.value));

    if (absentIds.length === 0) {
        notify("Valitse vähintään yksi työntekijä.", true);
        return;
    }

    setBusy(true);

    notify("Muodostetaan uutta aikataulua...");

    try {
        activeProposal = await api(
            "/api/proposals",
            "POST",
            {
                date: schedule.date,
                absent_employee_ids: absentIds
            }
        );
        scheduleView = "proposed";
        render();

        notify(
            "Muutosehdotus on valmis. Tarkista muutokset ennen hyväksyntää."
        );

        $("proposal-panel").scrollIntoView({
            behavior: "smooth",
            block: "start"
        });

    } catch (error) {
        notify(error.message, true);

    } finally {
        setBusy(false);
    }
}


/**
 * Accept the active proposal on the server and reload
 * the updated schedule.
 */
async function acceptProposal() {
    if (busy || !activeProposal) {
        return;
    }

    setBusy(true);

    try {
        await api(
            `/api/proposals/${activeProposal.proposal_id}/accept`,
            "POST"
        );

        await loadSchedule();

        notify("Uusi aikataulu on hyväksytty.");

    } catch (error) {
        notify(error.message, true);

    } finally {
        setBusy(false);
    }
}


/**
 * Discard the active proposal without modifying
 * the accepted schedule.
 */
async function rejectProposal() {
    if (busy || !activeProposal) {
        return;
    }

    setBusy(true);

    try {
        await api(
            `/api/proposals/${activeProposal.proposal_id}`,
            "DELETE"
        );

        activeProposal = null;

        render();

        notify(
            "Ehdotus hylättiin. Alkuperäinen aikataulu säilyi."
        );

    } catch (error) {
        notify(error.message, true);

    } finally {
        setBusy(false);
    }
}

async function resetSchedule() {
    if (busy || !schedule) {
        return;
    }

    if (!confirm("Palautetaanko päivän alkuperäinen demotilanne?")) {
        return;
    }

    setBusy(true);

    try {
        await api(
            "/api/reset",
            "POST",
            { date: schedule.date }
        );

        await loadSchedule();

        notify("Päivän alkuperäinen aikataulu palautettiin.");

    } catch (error) {
        notify(error.message, true);

    } finally {
        setBusy(false);
    }
}


// Application initialization
async function initialize() {
    setBusy(true);

    try {
        const data = await api("/api/dates");

        for (const date of data.dates) {
            const option = document.createElement("option");

            option.value = date;
            option.textContent = formatDate(date);

            $("date-select").appendChild(option);
        }

        // Restore the previously selected date if it is still available.
        const savedDate = localStorage.getItem("cleanops_selected_date");
        const dateSelect = $("date-select");

        if (
            savedDate &&
            Array.from(dateSelect.options).some(
                option => option.value === savedDate
            )
        ) {
            dateSelect.value = savedDate;
        }

        await loadSchedule();

    } catch (error) {
        notify(error.message, true);

    } finally {
        setBusy(false);
    }
}


// UI event handlers
$("date-select").addEventListener("change", async () => {
    setBusy(true);

    try {
        await loadSchedule();
        $("notification").hidden = true;

    } catch (error) {
        if (schedule) {
            $("date-select").value = schedule.date;
        }
        notify(error.message, true);

    } finally {
        setBusy(false);
    }
});

$("generate-button").addEventListener(
    "click", generateProposal
);

$("accept-button").addEventListener(
    "click", acceptProposal
);

$("reject-button").addEventListener(
    "click", rejectProposal
);

$("reset-button").addEventListener(
    "click", resetSchedule
);

$("close-dialog").addEventListener("click", () => {
    $("site-dialog").close();
});

$("review-button").addEventListener("click", () => {
    $("proposal-panel").scrollIntoView({
        behavior: "smooth",
        block: "start"
    });
});

$("original-view-button").addEventListener(
    "click", () => {
        if (busy || !activeProposal) {
            return;
        }

        scheduleView = "original";
        render();
    }
);


$("proposed-view-button").addEventListener(
    "click", () => {
        if (busy || !activeProposal) {
            return;
        }

        scheduleView = "proposed";
        render();
    }
);

initialize();
