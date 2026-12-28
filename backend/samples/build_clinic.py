"""Builds the sample PDFs. Every clinic, rule and number in them is made up.

Run: python samples/build_clinic.py
"""

from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

HERE = Path(__file__).parent / "clinic"

# title, audience, pages. A page is a heading followed by paragraphs.
DOCUMENTS = [
    (
        "Scheduling and Follow-up Visits",
        "everyone",
        [
            [
                "Booking a visit",
                "New patients get a 40 minute visit. Returning patients get a 20 minute visit. Add 10 minutes when an interpreter is booked.",
                "Offer the first open slot with the patient's own provider. If nothing is open within 14 days, offer a visit with another provider on the same team.",
                "Same-day slots open at 7:30 AM. Do not give them out the day before, even when a patient asks.",
            ],
            [
                "Follow-up visits",
                "Before the patient leaves, book the follow-up visit the provider wrote on the visit summary. If the patient can't choose a date, add them to the callback list.",
                "Call everyone on the callback list within 2 business days. Try 3 times on different days. After the third try, send a letter and tell the provider.",
                "After a hospital stay, call the patient within 1 business day of learning about the discharge and offer a visit within 7 days.",
            ],
            [
                "Late arrivals and missed visits",
                "A patient who arrives up to 15 minutes late is still seen. After 15 minutes, ask the provider before turning anyone away.",
                "Patients can cancel without a fee up to 24 hours before the visit. Record later cancellations as missed visits.",
                "After 3 missed visits in 12 months, the front desk lead calls the patient to ask what would help. Never dismiss a patient from the clinic for missed visits without the practice manager's approval.",
            ],
        ],
    ),
    (
        "Prescription Refill Requests",
        "everyone",
        [
            [
                "Taking a request",
                "Refill requests come by phone, the patient portal or the pharmacy. Write down the patient's name, date of birth, the medicine, and the pharmacy.",
                "Tell the patient that refills take up to 3 business days. Do not promise a time of day.",
                "If the patient has fewer than 3 days of medicine left, mark the request urgent. Urgent requests go to the nurse on duty and are answered the same day.",
            ],
            [
                "Who can approve",
                "Front desk staff never approve refills. They pass each request to the provider's inbox.",
                "Nurses can approve a refill when the provider has already written a refill plan in the chart. Everything else needs the provider.",
                "Controlled medicines always need the provider, and are never refilled early or over the phone.",
            ],
            [
                "When a request is refused",
                "Call the patient the same day and explain the reason in plain words. Most refusals happen because the patient has not been seen in the last 12 months.",
                "Offer the next open visit while the patient is on the phone. The provider may allow one 30 day supply to cover the gap.",
            ],
        ],
    ),
    (
        "Vaccine Fridge Procedure",
        "everyone",
        [
            [
                "Daily checks",
                "Keep the vaccine fridge between 2 and 8 degrees Celsius. Aim for 5 degrees.",
                "Read and write down the temperature twice each workday, at opening and at closing. Sign your initials next to each reading.",
                "Never store food or drinks in this fridge. Keep full water bottles on the empty shelves, because they help hold the temperature steady.",
            ],
            [
                "When the alarm sounds",
                "Close the door and check that the plug is in. Write down the time and the temperature.",
                "If the temperature is still out of range after 10 minutes, move the vaccines to the backup fridge in Room 6. Put a sign on the box that says DO NOT USE.",
                "Do not throw anything away. Call the vaccine coordinator, who will ask the maker whether the vaccines can still be used.",
            ],
        ],
    ),
    (
        "Medical Records and Privacy",
        "everyone",
        [
            [
                "Requests for records",
                "Patients can ask for a copy of their records with Form R-2. Check a photo ID before handing over anything.",
                "Send the copy within 10 business days. The first copy each year is free. Later copies cost 15 dollars.",
                "A family member needs the patient's signed permission, even when they came along to the visit.",
            ],
            [
                "Phone calls and messages",
                "Before you discuss anything by phone, confirm the caller's full name, date of birth and home address.",
                "Voicemail messages say only your name, the clinic's name and the number to call. Never mention a test, a result or a medicine.",
                "Do not send patient details by personal email or text message.",
            ],
            [
                "If something goes wrong",
                "Tell the privacy officer within 1 hour if a paper, screen or message reached the wrong person. Do this even if you are not sure.",
                "Do not try to fix it alone, and do not delete the message. The privacy officer decides what happens next and who must be told.",
            ],
        ],
    ),
    (
        "Language Help and Access",
        "everyone",
        [
            [
                "Interpreters",
                "Interpreters are free for every patient. Book one at least 2 business days ahead by calling extension 414.",
                "For a visit today, use the phone interpreter line. It covers more than 200 languages and is open all day and night.",
                "Do not ask children to interpret. Another adult may help only if the patient asks for that person and the provider agrees.",
            ],
            [
                "Getting into the building",
                "The ramp is on the east side, next to the pharmacy. Two wheelchairs are kept behind the front desk.",
                "Service animals are welcome in every room except the procedure room. Do not ask for papers.",
                "Large print forms are in the blue folder at the front desk. Staff can also read any form aloud in a private room.",
            ],
        ],
    ),
    (
        "Billing Adjustments",
        "managers",
        [
            [
                "Write-offs",
                "A supervisor can write off up to 50 dollars per account. The practice manager can approve up to 500 dollars. Anything higher goes to the clinic director.",
                "Every write-off needs a reason code and a short note. The finance lead reviews the full list on the first Monday of each month.",
            ],
            [
                "Payment plans",
                "Offer a payment plan for any balance above 100 dollars. Plans run for up to 12 months with no interest.",
                "If a patient misses 2 payments in a row, call before doing anything else. Do not send an account to collections without the clinic director's signature.",
            ],
        ],
    ),
]


def build() -> None:
    styles = getSampleStyleSheet()
    styles["BodyText"].fontSize = 12
    styles["BodyText"].leading = 17
    for title, _audience, pages in DOCUMENTS:
        name = title.lower().replace(" ", "-") + ".pdf"
        story = []
        for number, (heading, *paragraphs) in enumerate(pages, start=1):
            if number == 1:
                story += [
                    Paragraph(title, styles["Title"]),
                    Paragraph(
                        "Cottonwood Family Clinic. Made-up sample document.", styles["Italic"]
                    ),
                    Spacer(1, 14),
                ]
            else:
                story.append(PageBreak())
            story.append(Paragraph(heading, styles["Heading2"]))
            for paragraph in paragraphs:
                story += [Paragraph(paragraph, styles["BodyText"]), Spacer(1, 8)]
        # invariant=1 gives the same bytes every time, so the app can spot a duplicate.
        SimpleDocTemplate(str(HERE / name), pagesize=letter, title=title, invariant=1).build(story)


if __name__ == "__main__":
    build()
