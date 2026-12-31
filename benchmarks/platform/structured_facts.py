"""Hand-written table and JSON cases. Locked before table and JSON checking was written.

Each entry: (question, source, headers, right rows, wrong rows, right JSON, wrong JSON).
Every wrong version changes one value. All organisations are fictional.
"""

DEVELOPMENT = [
    (
        "What do tickets cost?",
        "An adult ticket costs 12 pounds. A child ticket costs 7 pounds.",
        ["Ticket", "Price"],
        [["Adult", "12 pounds"], ["Child", "7 pounds"]],
        [["Adult", "12 pounds"], ["Child", "9 pounds"]],
        {"adult_ticket_price": 12, "child_ticket_price": 7},
        {"adult_ticket_price": 12, "child_ticket_price": 9},
    ),
    (
        "When is the pool open?",
        "The pool opens at 7 am on weekdays. The pool opens at 9 am on weekends.",
        ["Days", "Opening time"],
        [["Weekdays", "7 am"], ["Weekends", "9 am"]],
        [["Weekdays", "6 am"], ["Weekends", "9 am"]],
        {"weekday_opening_time": "7 am", "weekend_opening_time": "9 am"},
        {"weekday_opening_time": "6 am", "weekend_opening_time": "9 am"},
    ),
    (
        "What is in order C-51?",
        "Order C-51 contains 4 chairs and was shipped on Tuesday.",
        ["Order", "Chairs", "Shipping day"],
        [["C-51", "4", "Tuesday"]],
        [["C-51", "4", "Friday"]],
        {"order_id": "C-51", "chairs": 4, "shipping_day": "Tuesday"},
        {"order_id": "C-51", "chairs": 4, "shipping_day": "Friday"},
    ),
    (
        "What plans are there?",
        "The basic plan includes 10 gigabytes of storage. The premium plan includes 200 gigabytes of storage.",
        ["Plan", "Storage"],
        [["Basic", "10 gigabytes"], ["Premium", "200 gigabytes"]],
        [["Basic", "10 gigabytes"], ["Premium", "500 gigabytes"]],
        {
            "plans": [
                {"name": "basic", "storage_gigabytes": 10},
                {"name": "premium", "storage_gigabytes": 200},
            ]
        },
        {
            "plans": [
                {"name": "basic", "storage_gigabytes": 10},
                {"name": "premium", "storage_gigabytes": 500},
            ]
        },
    ),
]

VALIDATION = [
    (
        "What are the parking charges?",
        "Parking costs 3 dollars for one hour. Parking costs 15 dollars for a full day.",
        ["Stay", "Charge"],
        [["One hour", "3 dollars"], ["Full day", "15 dollars"]],
        [["One hour", "3 dollars"], ["Full day", "25 dollars"]],
        {"one_hour_parking_dollars": 3, "full_day_parking_dollars": 15},
        {"one_hour_parking_dollars": 3, "full_day_parking_dollars": 25},
    ),
    (
        "How long is each course?",
        "The beginner course lasts six weeks. The advanced course lasts ten weeks.",
        ["Course", "Length"],
        [["Beginner", "six weeks"], ["Advanced", "ten weeks"]],
        [["Beginner", "six weeks"], ["Advanced", "four weeks"]],
        {"beginner_course_weeks": 6, "advanced_course_weeks": 10},
        {"beginner_course_weeks": 6, "advanced_course_weeks": 4},
    ),
    (
        "Who manages each office?",
        "The Leeds office is managed by Farah. The Bristol office is managed by Tomas.",
        ["Office", "Manager"],
        [["Leeds", "Farah"], ["Bristol", "Tomas"]],
        [["Leeds", "Tomas"], ["Bristol", "Farah"]],
        {"leeds_manager": "Farah", "bristol_manager": "Tomas"},
        {"leeds_manager": "Tomas", "bristol_manager": "Farah"},
    ),
    (
        "What is the status of invoice 208?",
        "Invoice 208 is for 640 dollars and was paid on 4 May.",
        ["Invoice", "Amount", "Paid on"],
        [["208", "640 dollars", "4 May"]],
        [["208", "460 dollars", "4 May"]],
        {"invoice": 208, "amount_dollars": 640, "paid_on": "4 May"},
        {"invoice": 208, "amount_dollars": 460, "paid_on": "4 May"},
    ),
    (
        "What are the room sizes?",
        "The Oak room seats 40 people. The Elm room seats 12 people.",
        ["Room", "Seats"],
        [["Oak", "40"], ["Elm", "12"]],
        [["Oak", "40"], ["Elm", "20"]],
        {"rooms": [{"name": "Oak", "seats": 40}, {"name": "Elm", "seats": 12}]},
        {"rooms": [{"name": "Oak", "seats": 40}, {"name": "Elm", "seats": 20}]},
    ),
    (
        "What is the baggage allowance?",
        "Standard passengers may check in one bag. Business passengers may check in three bags.",
        ["Passenger type", "Checked bags"],
        [["Standard", "one"], ["Business", "three"]],
        [["Standard", "two"], ["Business", "three"]],
        {"standard_checked_bags": 1, "business_checked_bags": 3},
        {"standard_checked_bags": 2, "business_checked_bags": 3},
    ),
    (
        "When do the trains run?",
        "The first train leaves at 5 am. The last train leaves at 11 pm.",
        ["Train", "Departure"],
        [["First", "5 am"], ["Last", "11 pm"]],
        [["First", "5 am"], ["Last", "9 pm"]],
        {"first_train": "5 am", "last_train": "11 pm"},
        {"first_train": "5 am", "last_train": "9 pm"},
    ),
    (
        "Is each item in stock?",
        "The blue lamp is in stock. The red lamp is sold out.",
        ["Item", "Availability"],
        [["Blue lamp", "in stock"], ["Red lamp", "sold out"]],
        [["Blue lamp", "in stock"], ["Red lamp", "in stock"]],
        {"blue_lamp": "in stock", "red_lamp": "sold out"},
        {"blue_lamp": "in stock", "red_lamp": "in stock"},
    ),
]


def table(headers, rows):
    line = lambda cells: "| " + " | ".join(cells) + " |"  # noqa: E731
    return "\n".join([line(headers), line(["---"] * len(headers)), *map(line, rows)])
