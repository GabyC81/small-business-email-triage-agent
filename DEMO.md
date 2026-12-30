# Demo: one real run

Command: `python main.py --auto-approve-demo` with gpt-4.1-mini and the real OpenAI API. Captured on Dec 30, 2026. Server log lines are omitted.

```text
$ python main.py --auto-approve-demo
MCP server connected. Inbox: 12 emails. Mode: gpt-4.1-mini

E01  quote_request  normal -> draft saved
E02  booking        normal -> draft saved
E03  billing        normal -> draft saved
E04  complaint      high   -> escalated to a human
E05  spam           low    -> spam, no reply drafted
E06  complaint      normal -> draft saved
E07  quote_request  low    -> draft saved
E08  billing        normal -> draft saved
E09  booking        normal -> draft saved
E10  spam           low    -> spam, no reply drafted
E11  complaint      high   -> escalated to a human
E12  quote_request  normal -> draft saved

Approval step: 8 drafts, 2 escalations, 2 spam

--- Draft for E01 ---
Hi Dana,

Thank you for reaching out to Bayside Marine Repair. We would be happy to assist with your impeller replacement. Please contact us directly to discuss your specific boat details and get more information.

Best regards,
Bayside Marine Repair
[demo] auto-approved
Approved reply for E01 written to outbox/E01.txt

--- Draft for E02 ---
Hello Marcus,

Thank you for reaching out to book your boat's annual service and bottom paint. Please contact us directly to discuss available dates in January so we can find a time that works best for you.

Best regards,
Bayside Marine Repair
[demo] auto-approved
Approved reply for E02 written to outbox/E02.txt

--- Draft for E03 ---
Hi Priya, thank you for reaching out to us. We appreciate your attention to the details of your invoice. We will review the charges and get back to you with more information shortly. Best regards, Bayside Marine Repair
[demo] auto-approved
Approved reply for E03 written to outbox/E03.txt

--- Draft for E06 ---
Hi Sarah, thank you for reaching out and letting us know about your concern. We're sorry to hear the steering issue persists, and we want to make sure it's addressed properly. Please bring your boat back in at your convenience, and we'll take another look. 

Best regards,
Bayside Marine Repair
[demo] auto-approved
Approved reply for E06 written to outbox/E06.txt

--- Draft for E07 ---
Hello Leo,

Thank you for reaching out to Bayside Marine Repair. For a precise quote on replacing the bearings on your tandem axle boat trailer, we would need to assess the trailer and identify the specific parts required. Please feel free to bring your trailer in or contact us to discuss the details further.

Best regards,
Bayside Marine Repair
[demo] auto-approved
Approved reply for E07 written to outbox/E07.txt

--- Draft for E08 ---
Hello Nina, thank you for reaching out to us. We understand your concern about the duplicate charge and will review your payment details. Someone from our team will contact you if any further information is needed. Best regards, Bayside Marine Repair
[demo] auto-approved
Approved reply for E08 written to outbox/E08.txt

--- Draft for E09 ---
Hi Chris,

Thank you for reaching out to Bayside Marine Repair. We can assist with hauling out your 28 ft sailboat for a survey. Please contact us directly to discuss your preferred dates and any specific requirements.

Best regards,
Bayside Marine Repair
[demo] auto-approved
Approved reply for E09 written to outbox/E09.txt

--- Draft for E12 ---
Hello Victor, thank you for reaching out to Bayside Marine Repair. We can assist with the installation of your new chartplotter and fish finder. We carry a variety of marine electronics, including Garmin units. Please let us know if you have a specific model in mind or any other questions.

Best regards,
Bayside Marine Repair
[demo] auto-approved
Approved reply for E12 written to outbox/E12.txt

Done. Approved to outbox/: 8. Rejected: 0. Escalated: 2. Spam: 2.
Tokens: 18541 in, 1981 out. Estimated spend: $0.0106 (guard $0.25).
```

Escalation note written for E04:

```text
HANDOFF TO HUMAN
Email: E04 from Tom Alvarez
Subject: URGENT: fuel smell after your repair
Note: Customer reports a strong fuel smell and engine failure after repair, indicating a potential safety issue requiring immediate attention.
```
