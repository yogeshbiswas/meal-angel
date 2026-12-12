# Meal Angel Roadmap

## Vision

Meal Angel is a free phone line for anyone who is hungry. You call, a kind voice asks where you are, and it tells you where you can eat **right now**: food pantries, soup kitchens, and places of worship such as gurdwaras (langar), temples, churches, and mosques.

No smartphone, app, internet, or sign-up is needed. Any phone works, at any hour.

Meal Angel started at the Twilio Voice AI Hackathon, but the goal is bigger than the hackathon: a service that really helps hungry people, built to outlive the event.

## Principles

- **Dignity first.** No judgment, no questions about why someone is hungry. Everyone is welcome.
- **Never send someone to a closed door.** Only share places that are open now, and keep the hours correct.
- **Honesty.** Never invent places, addresses, or hours. Say clearly when data is only an example.
- **Privacy.** Do not store who called or what they said.
- **Safety.** Gently share the 988 Suicide & Crisis Lifeline and 911 when someone needs them, then keep helping.
- **Patience.** Never rush or cut off a caller.

## Phase 1: Core voice line (in progress)

- [x] Find free food places open right now, by area, in America/Phoenix time
- [x] Food list file with validation and sample places (gurdwara with daily langar, church, temple, pantry, soup kitchen)
- [x] Claude voice agent with a warm, patient system prompt
- [x] Etiquette tips for places of worship ("everyone is welcome, whatever their religion")
- [x] Knows the current time, says "today" and "tomorrow"
- [x] Offers an open place in a nearby area when nothing is open in the caller's area
- [x] Honest "test mode" message while places are sample data
- [x] 988 and 911 crisis guidance
- [x] Twilio ConversationRelay phone connection with signature checking
- [x] Automated tests
- [ ] README with setup steps
- [ ] First real end-to-end phone call

## Hackathon goals (deadline: January 25, 2027)

- [ ] Always-on hosting, so the number works without a laptop running
- [ ] **Morning check calls:** Meal Angel calls each place to confirm today's hours and updates the list
- [ ] A small pilot with a few **real, verified** places, listed only with their permission
- [ ] **SMS:** text the address to the caller after the call (needs US A2P 10DLC registration)
- [ ] **Share Food (first version):** restaurants call in leftover meals with a pickup time, and callers reserve a meal with an SMS pickup code
- [ ] Demo video (under 3 minutes) and Devpost write-up

## Real-world launch (after the hackathon)

### Food sources
- [ ] **Share Food (full):** restaurants and families share leftovers. Families never share a home address. Pickup happens at a safe public place (library, grocery store entrance) in a set time window, with reserved spots and pickup codes so there is no crowd.
- [ ] **Helping Hands:** when nothing is open, Meal Angel texts registered volunteers. A helper can meet the caller at a public, well-lit 24/7 place (inside a gas station or 24-hour store) to buy a meal. Phone numbers stay hidden through the Meal Angel number. First helper to reply is matched; others are thanked.
- [ ] **Community fridges:** public fridges that anyone can use, often 24/7
- [ ] More place types and more cities

### Reach and access
- [ ] Spanish, then other languages spoken by callers
- [ ] Extra patience settings for callers who stammer or speak slowly
- [ ] Works well on basic phones and landlines

### Trust and operations
- [ ] Partnerships with food banks, 211, gurdwaras, temples, churches, mosques, and pantries
- [ ] A simple way for places to update their own hours by phone or text
- [ ] Privacy policy, and no storage of call content
- [ ] Monitoring and alerts when something breaks
- [ ] Sustainable funding for phone and AI costs (grants, sponsors, partners)

## Get involved

If you run a food program, want to sponsor phone and AI costs, or want to help build Meal Angel, please open an issue on this repository. Every free meal that reaches someone who needs it matters.
