### 1. Customer / End User

**Existing Fraud Types:**

- **Transaction Fraud:**  
  *Example:* A customer uses their own account to make purchases, but the goods are never intended for personal use. Instead, they buy items for someone else who reimburses them in cash, helping that person hide their spending. The system sees a  normal purchase, but the real buyer is hidden.

  **Is It Possible to Detect Illegal Purchases Using System Data?**

**What Data Does the Payment Aggregator Have?**
- Transaction records: user ID, merchant ID, amount, payment method, timestamp, product description.
- Merchant information: business details, product catalog, transaction history.
- Delivery details: shipping address, recipient name (if provided).
- User history: past purchases, refund requests, beneficiary additions, payment patterns.

**How Detection Might Work:**

1. **Pattern Analysis:**
   - Look for users who repeatedly buy certain “cover” products (e.g., “health supplements”) from merchants flagged for suspicious activity.
   - Identify merchants with unusual product catalogs, frequent name changes, or high-risk keywords.
   - Spot delivery addresses that are used for multiple unrelated purchases or by multiple users.

2. **Anomaly Detection:**
   - Flag transactions where the product description changes often for the same merchant.
   - Detect users who split payments or use multiple accounts for similar purchases.
   - Monitor for high-value or frequent purchases of items that are commonly used as covers for illegal goods.

3. **Cross-Referencing:**
   - Compare merchant and product data with external blacklists or regulatory databases.
   - Use law enforcement or regulatory alerts to flag known illegal sellers.

4. **Machine Learning & Advanced Analytics:**
   - Train models to recognize suspicious transaction patterns, merchant behaviors, or user activities.
   - Use network analysis to find links between users, merchants, and delivery addresses.

**Limitations:**
- If merchants and customers are careful to disguise product names and rotate details, detection is very difficult.
- The system may not have access to the true nature of the goods or external intelligence about illegal sellers.
- Many legitimate transactions will look similar to fraudulent ones, leading to false positives.

**How to Improve Detection:**
- Regularly update risk models and keyword lists for cover products.
- Integrate external data sources (law enforcement, regulatory alerts, blacklists).
- Use AI/ML to analyze large volumes of data for hidden patterns.
- Conduct manual reviews of flagged merchants and transactions.

**Summary:**  
It is possible to detect some illegal purchases using system data, especially with advanced analytics and external data sources. However, sophisticated fraudsters can make detection very difficult by disguising their activity. Continuous improvement of data analysis and collaboration with authorities is essential for effective detection.

- **Money Mule Activity:**  
  *Example:* A customer receives money from several people into their PayBridge account and then quickly sends it out to other accounts or withdraws it. They are acting as a "middleman" to move money for others, often for criminal purposes. Each transaction looks normal, but the pattern of receiving and sending money for others is suspicious.

- **Refund Abuse:**  
  *Example:* A customer repeatedly buys products and then claims they were not delivered or were faulty, requesting refunds each time. They exploit the platform’s refund policy to get money back, even though they received the goods.

- **Regulatory Violation:**  
  *Example:* A customer tries to buy restricted items (like prescription drugs or banned electronics) from foreign merchants using PayBridge, bypassing local laws. The system sees a normal transaction, but the item is not allowed.

**Additional Fraud Scenarios:**

- **Account Cycling Fraud:**  
  *Example:* One person creates several accounts with slightly different names (e.g., "Amit Kumar", "Amit K.", "A. Kumar"). They use these accounts to send money between themselves, making it look like normal payments. This helps them hide where the money is coming from or going.

- **Beneficiary Chaining:**  
  *Example:* A customer adds a new beneficiary, sends money, then that beneficiary quickly adds another and sends money again. This creates a chain of transfers, making it hard to track the final recipient.

- **Split Payments for Evasion:**  
  *Example:* A customer wants to send a large amount of money, but knows big transactions are checked for fraud. So, they split the amount into many small payments to different merchants or beneficiaries. Each payment is too small to trigger an alert, but together they move a large sum.

---

### 2. Merchant

**Existing Fraud Types:**

- **Refund Abuse:**  
  *Example:* A merchant issues multiple refunds for the same product to different customers, even though only one was returned. They use fake claims to drain money from the platform.

- **Merchant Collusion:**  
  *Example:* Two merchants agree to process fake sales and refunds for each other. Merchant A pretends to sell to Merchant B, then refunds the payment. They repeat this, moving money back and forth to hide its origin.

- **Payout Manipulation:**  
  *Example:* After a series of suspicious transactions, a merchant requests immediate payout before the fraud is detected. They quickly withdraw the money and disappear.

- **Regulatory Violation:**  
  *Example:* A merchant sells products that are banned or restricted in the country, but lists them as something else (e.g., selling illegal software as "consulting services").

- **Onboarding Fraud:**  
  *Example:* A merchant submits fake or altered documents to pass KYC/AML checks and opens an account to process illegal transactions.

**Additional Fraud Scenarios:**

- **Layered Service Fraud:**  
  *Example:* A merchant offers a legitimate service (like web hosting) but secretly includes illegal services (like gambling) in the same payment. Customers pay for "web hosting," but part of the money is for gambling. The system only sees the legal service.

- **Merchant Identity Rotation:**  
  *Example:* A fraudster creates multiple merchant accounts with slightly different business names and documents. When one account is flagged or suspended, they switch to another and continue the fraud.

- **False Chargeback Collaboration:**  
  *Example:* A merchant and a customer agree to process a sale, then the customer files a chargeback claiming non-receipt. The merchant pretends to contest the chargeback but actually helps the customer win, and they split the refunded money.

---

### 3. Aggregator / Platform

**Existing Fraud Types:**

- **Fraud Rings:**  
  *Example:* The platform fails to detect a group of merchants and customers working together to process fake transactions and refunds, moving money in circles to hide its origin.

- **AML/KYC Evasion:**  
  *Example:* The platform relaxes KYC/AML checks for certain merchants to onboard them quickly, increasing transaction volume but exposing the system to risk.

- **Onboarding Fraud:**  
  *Example:* The platform accepts fake documents from merchants or customers without proper verification, allowing fraudulent users to join.

- **Regulatory Violation:**  
  *Example:* The platform processes transactions for banned goods or services, ignoring local laws to boost business.

**Additional Fraud Scenarios:**

- **Shadow Whitelisting:**  
  *Example:* Someone working at PayBridge secretly marks certain merchants or customers as "trusted," so their transactions are never checked for fraud. These users can do risky things without being stopped.

- **Privilege Escalation Abuse:**  
  *Example:* An employee at PayBridge gives themselves or a friend extra permissions in the system, allowing them to approve payouts, change records, or bypass controls. They use these powers to help certain merchants or customers commit fraud.

- **Delayed Audit Fraud:**  
  *Example:* The platform intentionally delays or skips regular audits, allowing ongoing fraud to continue for months. By the time an audit happens, the evidence is gone or too old to act on.

---

**Summary Table (with clear examples):**

| Persona     | Fraud Scenario / Threat Signal                | Clear Example                           |
|-------------|-----------------------------------------------|-----------------------------------------|
| Customer    | Transaction fraud                             | Buys goods for someone else to hide spending |
|             | Money mule activity                           | Receives and sends money for others     |
|             | Refund abuse                                  | Claims refunds for goods received       |
|             | Regulatory violation                          | Buys restricted items from abroad       |
|             | Account cycling                               | Creates multiple accounts to move money |
|             | Beneficiary chaining                          | Chains transfers through many accounts  |
|             | Split payments for evasion                    | Splits large payment into small ones    |
| Merchant    | Refund abuse                                  | Issues multiple refunds for one product |
|             | Merchant collusion                            | Processes fake sales/refunds with others|
|             | Payout manipulation                           | Requests quick payout after fraud       |
|             | Regulatory violation                          | Sells banned goods as legal items       |
|             | Onboarding fraud                              | Submits fake documents to join          |
|             | Layered service fraud                         | Bundles illegal service in legal payment|
|             | Merchant identity rotation                    | Switches between multiple merchant accounts|
|             | False chargeback collaboration                | Colludes with customer on chargeback    |
| Aggregator  | Fraud rings                                   | Fails to detect group moving money      |
|             | AML/KYC evasion                               | Skips checks for certain merchants      |
|             | Onboarding fraud                              | Accepts fake documents                  |
|             | Regulatory violation                          | Processes banned transactions           |
|             | Shadow whitelisting                           | Secretly marks users as trusted         |
|             | Privilege escalation abuse                    | Abuses admin powers to help fraudsters  |
|             | Delayed audit fraud                           | Skips audits to hide ongoing fraud      |

