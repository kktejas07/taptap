# Testing Tap Tap on real phones

Do this with the server in test mode. The charge screen shows a "Test mode" note; if it does not, stop, because payments would be real.

You need two phones if you can: one Android 8 or newer for the shop, any second phone for the customer.
Install the app from a `preview` build (see `BUILD.md`).

| # | Do this | Should happen |
| --- | --- | --- |
| 1 | Open the app, sign in with your email | A 6-digit code arrives by email and works |
| 2 | Choose "I run a shop", add the shop and a UPI ID | You reach the charge screen, with the test mode note |
| 3 | Charge ₹1 by UPI / QR, then press "Simulate the customer's payment" | The paid screen shows ₹1, and the receipt opens |
| 4 | Set an owner PIN, then refund with a wrong PIN, then the right one | The wrong PIN is refused, the right one refunds |
| 5 | Type a wrong PIN five times | The app says to try again in 15 minutes |
| 6 | Settings, Staff phones: join with the second phone | The second phone can charge but cannot refund |
| 7 | Second phone: sign in with another email, "I want to pay with Tap Tap", show the code | The shop phone scans the QR and fills in the 6 digits |
| 8 | Approve the payment on the customer's phone | Both phones show it as paid within a few seconds |
| 9 | Turn on the app lock, leave the app for a minute, come back | It asks for your fingerprint, face or screen lock |
| 10 | Turn on flight mode on a payment screen, then turn it off | It says there is no connection, then recovers by itself |
| 11 | Change the language to Hindi, Telugu and Arabic | The main screens change; Arabic flips after reopening the app |

Not testable yet: payment alerts on the phone need a push key (see "Alerts" in the readme). Tapping a customer's phone to share the UPI
link only appears when Razorpay sends the UPI text with the QR, and UPI apps may ignore it. A card tap in India needs the Razorpay card device.

Write down the phone model, Android version, the step number and what you saw for anything that fails.
