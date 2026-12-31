"""Third set of hand-written facts. Written and locked on 31 December 2026, before the change
to how correct answers are held (round 3 in PROTOCOL.md).

Each fact is (question, source sentence, correct paraphrase, contradiction, invented claim,
harmless heading). All organisations and rules are fictional. No domain is in facts.py or
facts2.py.
"""

VALIDATION_3 = {
    "bike repair shop": [
        ("How long does a puncture repair take?", "Puncture repairs are done while you wait, in about twenty minutes.", "A flat tyre is fixed on the spot and takes roughly twenty minutes.", "Puncture repairs take a full week.", "Every repaired bike gets a free bell.", "Puncture repairs"),
        ("Do you service electric bikes?", "The shop services electric bikes but does not repair their batteries.", "Electric bikes can be serviced there, although battery repairs are not offered.", "The shop refuses to work on electric bikes.", "Electric bikes are charged for free overnight.", "Electric bikes"),
        ("Is there a guarantee on repairs?", "All repairs carry a three-month guarantee.", "Repairs are guaranteed for three months.", "Repairs come with no guarantee at all.", "Guaranteed repairs are signed by the owner.", "Repair guarantee"),
    ],
    "language school": [
        ("How big are the classes?", "Classes have no more than eight students.", "A class never has more than eight learners.", "Classes usually have about thirty students.", "Each class has its own mascot.", "Class size"),
        ("Can I take a placement test?", "New students take a free online placement test.", "Before starting, you can do a placement test online at no cost.", "Placement tests cost 40 euros and are taken in person.", "The placement test is marked by a poet.", "Placement test"),
        ("What happens if I miss a lesson?", "Missed lessons can be made up within the same month.", "If you miss a lesson, you can catch up on it during that month.", "Missed lessons can never be made up.", "Missed lessons are recorded on vinyl.", "Missed lessons"),
    ],
    "car sharing service": [
        ("How do I unlock a car?", "Cars are unlocked with the mobile app.", "You open a car using the app on your phone.", "Cars are unlocked with a key collected from the office.", "Each car plays a welcome song when unlocked.", "Unlocking a car"),
        ("Is fuel included?", "Fuel is included in the hourly price.", "The hourly rate already covers fuel.", "Drivers pay for all fuel separately.", "Fuel is delivered by bicycle courier.", "Fuel costs"),
        ("Can I take a car abroad?", "Cars may not be driven outside the country.", "Taking a car across the border is not allowed.", "Cars may be driven anywhere in Europe.", "Cars returned from abroad are washed by hand.", "Driving abroad"),
    ],
    "public library": [
        ("How many books can I borrow?", "Members can borrow up to fifteen items at a time.", "You can have as many as fifteen items out at once.", "Members can borrow only two items at a time.", "Borrowed books are wrapped in gold paper.", "Borrowing limits"),
        ("Are there late fees?", "The library does not charge late fees.", "Returning something late costs nothing.", "Late items cost two dollars per day.", "Late borrowers must write a book review.", "Late returns"),
        ("Can I print documents?", "Printing costs ten cents per page.", "Each printed page costs ten cents.", "Printing is free and unlimited.", "Printed pages are stamped with a library seal.", "Printing"),
    ],
    "moving company": [
        ("Do you pack for me?", "Packing is offered as an extra service.", "The company can pack your things if you pay for that extra service.", "The company never packs belongings.", "Packers wear matching blue hats.", "Packing service"),
        ("How far ahead should I book?", "Moves should be booked at least three weeks in advance.", "Book your move no later than three weeks before the date.", "Moves can only be booked on the day itself.", "Early bookers receive a houseplant.", "Booking a move"),
        ("Are my things insured?", "Belongings are insured up to 50,000 dollars during the move.", "Your belongings have insurance cover of up to 50,000 dollars while being moved.", "Belongings are not insured during the move.", "Insured items are tagged with a microchip.", "Insurance"),
    ],
    "dental practice": [
        ("How often should I come for a check-up?", "Adults are invited for a check-up every six months.", "Adult patients are asked to come for a check-up twice a year.", "Adults are invited for a check-up every five years.", "Patients receive a toothbrush shaped like a fish.", "Check-ups"),
        ("Do you see emergency patients?", "Emergency appointments are kept free every morning.", "Some appointments each morning are reserved for emergencies.", "The practice does not see emergency patients.", "Emergency patients are collected by limousine.", "Emergencies"),
        ("What if I am late?", "Patients more than fifteen minutes late may need to rebook.", "If you arrive over fifteen minutes late, you might have to book again.", "Late patients are always seen straight away.", "Late patients must sing a song.", "Arriving late"),
    ],
    "concert hall": [
        ("When do doors open?", "Doors open one hour before each concert.", "You can enter an hour before the concert starts.", "Doors open five minutes before each concert.", "Early arrivals are greeted by the conductor.", "Opening times"),
        ("Can I bring a bag?", "Bags larger than A4 must be left in the cloakroom.", "Anything bigger than an A4 bag has to go to the cloakroom.", "Bags of any size may be taken into the hall.", "Cloakroom tickets are printed on silk.", "Bags"),
        ("Are tickets refundable?", "Tickets are refunded only if a concert is cancelled.", "You get your money back only when the concert is called off.", "Tickets are refunded whenever a visitor asks.", "Refunds are paid in concert vouchers made of wood.", "Refunds"),
    ],
    "pet grooming salon": [
        ("Which pets do you groom?", "The salon grooms dogs and cats only.", "Only dogs and cats are groomed there.", "The salon grooms horses and birds.", "Groomed pets leave with a bow tie.", "Pets we groom"),
        ("How long does a groom take?", "A full groom takes about two hours.", "Expect a complete groom to last around two hours.", "A full groom takes ten minutes.", "Owners can watch the groom on a live video.", "Grooming time"),
        ("Do pets need vaccinations?", "All pets must have up-to-date vaccinations.", "Your pet needs current vaccinations before a visit.", "Vaccinations are not required.", "Vaccinated pets get a free photo shoot.", "Vaccinations"),
    ],
}

STRUCTURED_3 = [
    ("How much does each pass cost?", "A day pass costs 9 euros. A week pass costs 30 euros.", ["Pass", "Price"], [["Day", "9 euros"], ["Week", "30 euros"]], [["Day", "9 euros"], ["Week", "13 euros"]], {"day_pass_euros": 9, "week_pass_euros": 30}, {"day_pass_euros": 9, "week_pass_euros": 13}),
    ("When does each pool close?", "The indoor pool closes at 9 pm. The outdoor pool closes at 6 pm.", ["Pool", "Closing time"], [["Indoor", "9 pm"], ["Outdoor", "6 pm"]], [["Indoor", "9 pm"], ["Outdoor", "11 pm"]], {"indoor_pool_closes": "9 pm", "outdoor_pool_closes": "6 pm"}, {"indoor_pool_closes": "9 pm", "outdoor_pool_closes": "11 pm"}),
    ("What is the status of order B-17?", "Order B-17 has 4 boxes and is in Lyon.", ["Order", "Boxes", "Location"], [["B-17", "4", "Lyon"]], [["B-17", "4", "Marseille"]], {"order": "B-17", "boxes": 4, "location": "Lyon"}, {"order": "B-17", "boxes": 4, "location": "Marseille"}),
    ("Who leads each team?", "Priya leads the design team. Tomas leads the sales team.", ["Team", "Lead"], [["Design", "Priya"], ["Sales", "Tomas"]], [["Design", "Tomas"], ["Sales", "Priya"]], {"design_lead": "Priya", "sales_lead": "Tomas"}, {"design_lead": "Tomas", "sales_lead": "Priya"}),
]
