# Creating, printing and assigning QR codes

Each QR code points to `{PUBLIC_APP_URL}/r/{slug}`: the customer review page for one **location** of one
business. The slug is random (8 characters) and never changes, so printed codes keep working even if you edit the
business name, logo or Google link.

## For shop owners

1. **Add your Google review link first**: *Settings → Locations & review links*. (It fills in automatically if you
   connect Google.) Without it, the QR page still collects ratings and drafts but can't send customers to Google.
2. Open **QR codes**. Every business starts with one code ("Counter QR"). Each branch you add gets its own.
3. Download:
   - **Printable card (PDF)**: A5 card with your shop name, the QR code, and a line in English plus your chosen
     customer-page language (Hindi or Bengali). Best for most shops.
   - **PNG**: for WhatsApp, bills, or designing your own standee.
   - **SVG**: for print shops making large banners. It stays sharp at any size.
4. **Print** at least 5 cm wide. Laminate it or put it in an acrylic stand at the billing counter. Avoid glossy
   surfaces under bright lights, which can make scanning harder.
5. **Test it**: scan the printed code with your phone and go through the page once.
6. Need codes for different spots (counter, bill folder, delivery bag)? Create one per spot under *New QR code*.
   The card shows page opens, AI drafts and "opened Google" taps per code, so you can see which spot works.
7. Lost or misplaced a code? *Disable this QR code* stops it immediately (the page says the link isn't active).
   Create a new one to replace it.

### Do's and don'ts (Google policy and honesty)

- ✅ Ask every customer, happy or not. The page offers the same Google button for every star rating.
- ✅ Let customers write in their own words. The AI only rewrites what they typed and never invents details.
- ❌ Don't offer discounts, gifts or cashback for reviews (Google prohibits incentivised reviews).
- ❌ Don't write reviews for customers or ask staff to post reviews.

## For administrators / agencies assigning codes to shops

- A code belongs to exactly one location of one business. To set up a shop for an owner: register (or have them
  register), create the business, add their branches under *Settings → Locations*, then download one card per branch.
- If you manage several shops, add yourself as a **manager** on each business (owner → *Settings → Team*) rather
  than sharing logins. Each business's data stays isolated from the others.
- `PUBLIC_APP_URL` is baked into every QR code. Set it to your final production domain **before** printing.
  Changing domains later means reprinting (or keeping a redirect from the old domain's `/r/*` paths).
