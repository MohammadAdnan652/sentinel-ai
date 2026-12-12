"""Second set of hand-written facts. Written and locked before the claim checker was changed.

Each fact is (question, source sentence, correct paraphrase, contradiction, invented claim,
harmless heading). All organisations and rules are fictional. No domain is in facts.py.
"""

VALIDATION_2 = {
    "ferry line": [
        ("How early should I arrive with a car?", "Cars must check in 45 minutes before departure.", "You need to check in 45 minutes before departure if you bring a car.", "Cars can check in up to the moment of departure.", "Every car receives a free wash on board.", "Checking in with a car"),
        ("Can I change my sailing?", "Passengers can change a sailing once without paying a fee.", "Your first change of sailing is free.", "Passengers must pay a fee for every change of sailing.", "Passengers who change a sailing receive a meal voucher.", "Changing your sailing"),
        ("Are bicycles allowed?", "Bicycles travel free on the lower deck.", "You can take a bicycle on the lower deck at no cost.", "Bicycles are banned from the ferry.", "Bicycles can be rented at the harbour.", "Travelling with a bicycle"),
    ],
    "veterinary clinic": [
        ("When are walk-in visits possible?", "Walk-in visits are accepted from 8 am to 10 am.", "You can walk in between 8 am and 10 am.", "The clinic never accepts walk-in visits.", "Walk-in visitors are given a numbered badge.", "Walk-in visits"),
        ("How do I get a repeat prescription?", "Repeat prescriptions need two days' notice.", "Ask for a repeat prescription two days in advance.", "Repeat prescriptions are ready within ten minutes.", "Repeat prescriptions are delivered by drone.", "Ordering repeat prescriptions"),
        ("Do you treat rabbits?", "The clinic treats dogs, cats and rabbits.", "Yes, rabbits are treated at the clinic.", "The clinic does not treat rabbits.", "The clinic breeds rabbits for schools.", "Animals we treat"),
    ],
    "storage company": [
        ("What is the shortest rental?", "The shortest rental period is one month.", "You have to rent for at least one month.", "Units can be rented for a single day.", "New customers get a padlock as a gift.", "Rental periods"),
        ("When can I reach my unit?", "Customers can reach their unit 24 hours a day.", "Your unit is open to you at any hour.", "Customers can reach their unit only on weekday mornings.", "Staff carry boxes to the unit on request.", "Access to your unit"),
        ("What may I not store?", "Food and fuel must not be stored in a unit.", "You are not allowed to store food or fuel.", "Food and fuel may be stored in any unit.", "Paintings are photographed on arrival.", "Items you cannot store"),
    ],
    "cooking class": [
        ("How long is a class?", "Each class lasts three hours.", "A class takes three hours.", "Each class lasts six hours.", "Each class ends with a written exam.", "Length of a class"),
        ("Do I need to bring an apron?", "Aprons are provided for every student.", "You do not need your own apron because one is provided.", "Students must bring their own apron.", "Aprons are sewn by local artists.", "What to bring"),
        ("What if I cancel?", "Cancellations made a week ahead are refunded in full.", "Cancel a week ahead and you get all your money back.", "Cancellations are never refunded.", "Cancelled places are given to charity.", "Cancelling your place"),
    ],
    "solar installer": [
        ("How long does installation take?", "A typical installation takes two days.", "Installing a typical system takes two days.", "A typical installation takes three weeks.", "Installers speak five languages.", "Installation times"),
        ("How long are panels guaranteed?", "Panels are guaranteed for 20 years.", "The guarantee on the panels lasts 20 years.", "Panels are guaranteed for 2 years.", "Panels are made from recycled bottles.", "Panel guarantee"),
        ("Who applies for the permit?", "The company applies for the building permit.", "The company handles the building permit application.", "Customers must apply for the building permit themselves.", "The mayor signs every building permit by hand.", "Building permits"),
    ],
    "swimming club": [
        ("What age can children join?", "Children can join from the age of six.", "A child has to be at least six to join.", "Children cannot join until the age of twelve.", "Children who join receive a medal.", "Joining age for children"),
        ("How often is training?", "Training takes place on Mondays and Thursdays.", "The club trains every Monday and Thursday.", "Training takes place only on Sundays.", "Training is filmed by a television crew.", "Training days"),
        ("What does membership cost?", "Membership costs 25 pounds a month.", "You pay 25 pounds each month to be a member.", "Membership costs 60 pounds a month.", "Members get a discount at a nearby cinema.", "Membership fees"),
    ],
    "print shop": [
        ("Which file type should I send?", "Files must be sent as PDF.", "Send your files in PDF format.", "Files must never be sent as PDF.", "Files are printed on a machine from 1920.", "Sending your files"),
        ("How fast are business cards?", "Business cards are ready in two working days.", "Your business cards will be ready after two working days.", "Business cards are ready in three weeks.", "Business cards come in a wooden box.", "Business card orders"),
        ("Can I see a proof?", "A free proof is sent before printing.", "Before printing, you receive a proof at no charge.", "No proof is sent before printing.", "Proofs are checked by a retired judge.", "Proofs before printing"),
    ],
    "community garden": [
        ("How do I get a plot?", "Plots are given out in April by lottery.", "A lottery in April decides who gets a plot.", "Plots are sold to the highest bidder.", "Every plot has its own greenhouse.", "Getting a plot"),
        ("May I use a hose?", "Hoses may be used only before 9 am.", "You can use a hose, but only before 9 am.", "Hoses may be used at any time of day.", "Hoses are replaced every spring.", "Using a hose"),
        ("Are dogs allowed?", "Dogs are not allowed in the garden.", "You cannot bring a dog into the garden.", "Dogs are welcome in the garden.", "Dogs guard the garden at night.", "Dogs in the garden"),
    ],
}

STRUCTURED_2 = [
    ("How much does each tour cost?", "The city tour costs 18 dollars. The river tour costs 32 dollars.", ["Tour", "Cost"], [["City", "18 dollars"], ["River", "32 dollars"]], [["City", "18 dollars"], ["River", "23 dollars"]], {"city_tour_cost_dollars": 18, "river_tour_cost_dollars": 32}, {"city_tour_cost_dollars": 18, "river_tour_cost_dollars": 23}),
    ("When does each shop open?", "The north shop opens at 8 am. The south shop opens at 10 am.", ["Shop", "Opening time"], [["North", "8 am"], ["South", "10 am"]], [["North", "8 am"], ["South", "7 am"]], {"north_shop_opening_time": "8 am", "south_shop_opening_time": "10 am"}, {"north_shop_opening_time": "8 am", "south_shop_opening_time": "7 am"}),
    ("What is the status of shipment K-88?", "Shipment K-88 weighs 12 kilograms and is in Hamburg.", ["Shipment", "Weight", "Location"], [["K-88", "12 kilograms", "Hamburg"]], [["K-88", "12 kilograms", "Rotterdam"]], {"shipment": "K-88", "weight_kilograms": 12, "location": "Hamburg"}, {"shipment": "K-88", "weight_kilograms": 12, "location": "Rotterdam"}),
    ("Who teaches each subject?", "Nadia teaches physics. Owen teaches history.", ["Subject", "Teacher"], [["Physics", "Nadia"], ["History", "Owen"]], [["Physics", "Owen"], ["History", "Nadia"]], {"physics_teacher": "Nadia", "history_teacher": "Owen"}, {"physics_teacher": "Owen", "history_teacher": "Nadia"}),
]
