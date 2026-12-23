/** The public front page. The mock messages use the bot's own wording (src/contain/messages.py). */
import type { Session } from "./auth";
import { html, Html } from "./html";
import { mark, page, ROOT, SOURCE, SUPPORT } from "./layout";
import { tile } from "./ui";

const JOINS = "Logging in also adds you to Contain Support, our Discord server.";

const login = html`<p class="actions"><a class="button discord" href="${ROOT}/login">Log in with Discord</a>
  <a class="button ghost" href="${SUPPORT}">Join the support server</a></p>
  <p class="fineprint">${JOINS} You can leave at any time.</p>`;

const enter = html`<p class="actions"><a class="button big" href="${ROOT}/servers">Open dashboard</a>
  <a class="button ghost" href="${SUPPORT}">Join the support server</a></p>`;

/** The panel as an owner sees it, with the defaults Contain ships with. */
const preview = html`<figure class="window">
  <div class="window-bar" aria-hidden="true"><i></i><i></i><i></i><span>eduolihez.com/app/contain</span></div>
  <div class="window-body">
    <div class="window-side" aria-hidden="true"><b>Birdwatchers</b><span class="here">Overview</span><span>Spam detection</span><span>Alerts</span><span>Repeated kicks</span><span>Hacked moderator accounts</span></div>
    <ul class="tiles">
      ${tile("Spam detection", "The same message in 3 channels within 1 minute gets a timeout of 1 hour.", true)}
      ${tile("Alerts", "Alerts go to #mod-log.")}
      ${tile("Repeated kicks", "Off. Kicks never turn into a ban.", false)}
      ${tile("Hacked moderator accounts", "Off. Moderator accounts are not watched.", false)}
    </ul>
  </div>
  <figcaption>An example server with the settings Contain starts with.</figcaption>
</figure>`;

const avatar = html`<span class="avatar" aria-hidden="true">${mark}</span>`;

const bot = (time: string, body: Html) => html`<div class="msg">${avatar}<div>
  <p class="who"><strong>Contain</strong> <span class="tag">APP</span> <span class="time">${time}</span></p>${body}</div></div>`;

const embed = (tone: "red" | "amber" | "teal", title: string, body: Html) =>
  html`<div class="embed ${tone}"><p class="embed-title">${title}</p>${body}</div>`;

const scene = html`<figure class="scene">
  <div class="waves">${["general", "memes", "help"].map((channel) => html`<div class="wave">
    <p class="channel">#${channel}</p>
    <p class="who"><strong>sam</strong> <span class="time">14:02</span></p>
    <p class="scam">FREE NITRO for everyone, claim before midnight: <span class="link">nitro-gift.example</span></p>
    <p class="removed">Removed by Contain</p></div>`)}</div>
  <div class="verdict">${bot("14:02", html`
    <p><span class="ping">@sam</span> posted the same message in 3 channels within 1 minute.</p>
    ${embed("red", "This account may be hacked", html`<p class="embed-label">What I did</p>
      <p>Deleted the messages, timed them out for 60 minutes and sent them a DM.</p>`)}`)}</div>
  <figcaption>An example: one hacked account, three channels, and the alert your moderators get.</figcaption>
</figure>`;

interface Feature {
  title: string;
  text: string;
  state: string;
  visual: Html;
}

const FEATURES: Feature[] = [
  {
    title: "Spam from hacked accounts",
    text: "The same message across several channels, or a link to a known scam site. Contain times the account out, deletes the messages and tells its owner how to take it back.",
    state: "On by default",
    visual: bot("14:02", html`<p>Hi, this is Contain, the security bot in <strong>Birdwatchers</strong>. I timed you out for 60 minutes because your account just posted the same message in several channels.</p>
      ${embed("amber", "Someone else may be using your account", html`<p class="embed-label">If you didn't post them</p>
        <ol><li>Change your Discord password.</li><li>Log out of all devices (User Settings &gt; Devices).</li><li>Turn on 2FA with an authenticator app.</li></ol>`)}`),
  },
  {
    title: "A trap for spam bots",
    text: "Set up a honeypot channel that members are told not to use. Any account that posts there is removed from the server, with a one-use invite to come back if it was a mistake.",
    state: "Set up with /honeypot",
    visual: html`<p class="channel">#do-not-write</p>${bot("09:00", html`<p class="shout">DO NOT WRITE IN THIS CHANNEL</p>
      <p>Anyone who sends a message here is <strong>kicked from the server automatically</strong>.</p>
      ${embed("red", "This is a honeypot", html`<p>It's a trap for hacked accounts and spam bots. You never need to write here, so mute the channel and move on.</p>`)}`)}`,
  },
  {
    title: "A moderator account gone wrong",
    text: "When a moderator starts banning, kicking or deleting in bulk, Contain takes their roles away, times them out and warns the owner. /restore gives the roles back once the account is safe.",
    state: "Off until you turn it on",
    visual: bot("03:41", html`<p><span class="ping">@alex</span> made 3 bans, kicks or deletions within 60 seconds.</p>
      ${embed("red", "This moderator account may be hacked", html`<p class="embed-label">What I did</p><p>Removed their roles, timed them out and sent them a DM.</p>`)}
      <p class="command">/restore <span class="ping">@alex</span></p>`),
  },
  {
    title: "What happened, in order",
    text: "Run /incident on a member to see Contain's actions and the server's audit log in one timeline. It is put together when you ask and not stored.",
    state: "Slash command",
    visual: html`<p class="command">/incident member: <span class="ping">@sam</span></p>
      <ol class="timeline">
        <li><span class="time">2 minutes ago</span> <strong>Contain</strong>: Compromised-account response (timeout+delete), 3 channels</li>
        <li><span class="time">2 minutes ago</span> <strong>Audit log</strong>: member update</li>
        <li><span class="time">3 days ago</span> <strong>Audit log</strong>: member role update</li>
      </ol>`,
  },
];

const STEPS: [string, string][] = [
  ["It watches", "Contain compares new messages with a short-lived fingerprint of recent ones, and checks links against known scam sites."],
  ["It steps in", "Timeout, deleted messages and a private message with recovery steps. You choose the limits."],
  ["You decide", "Your moderators get an alert that says what Contain did and what it could not do. What happens next is up to them."],
];

const FAQ: [string, Html][] = [
  ["Can I add Contain to my server?", html`Not yet. It is in early development and invites are closed. The <a href="${SUPPORT}">support server</a> is where that will be announced, and you can run your own copy from the <a href="${SOURCE}">source code</a>.`],
  ["Does it store my members' messages?", html`No. It reads messages to compare them and keeps only hashes and metadata, for 30 days by default. Never the text.`],
  ["Does it ban people?", html`By default it uses a timeout, which ends on its own. Bans for repeated kicks are a setting that stays off until you turn it on.`],
  ["Can it stop a hacked server owner?", html`No. Discord lets no bot act against the owner. Contain can only warn about it.`],
  ["Does it need Administrator?", html`No. It asks for the permissions it uses, and the panel shows you any that are missing.`],
  ["What happens when I log in?", html`Discord tells the panel who you are and which servers you own or administer. ${JOINS} The <a href="${ROOT}/privacy">privacy page</a> has the details.`],
];

export function landing(user: Session | null): Response {
  const actions = user ? enter : login;
  return page("Discord security bot for hacked accounts", html`
    <section class="stage"><div class="wrap">
      <div class="pitch">
        <p class="eyebrow">Incident response for Discord</p>
        <h1>Compromised accounts, contained.</h1>
        <p class="lead">When an account in your server is hacked and starts spreading scams, Contain stops it, cleans up and tells your moderators.</p>
        ${actions}
        <p class="status">Early development. Invites are not open yet.</p>
      </div>
      ${scene}
    </div></section>

    <section id="features" class="wrap block">
      <h2 class="heading">What it does when an account turns on you</h2>
      <div class="bento">${FEATURES.map((f) => html`<article class="feature">
        <p class="chip">${f.state}</p><h3>${f.title}</h3><p>${f.text}</p>
        <div class="mock">${f.visual}</div></article>`)}</div>
    </section>

    <section id="panel" class="wrap block showcase">
      <h2 class="heading">Your rules, from the browser</h2>
      <p class="intro">Choose how many channels count as spam, how long a timeout lasts and where alerts go. The server owner keeps the sensitive switches.</p>
      ${preview}
    </section>

    <section id="how" class="band"><div class="wrap block">
      <h2 class="heading">How it works</h2>
      <ol class="steps">${STEPS.map(([title, text]) => html`<li class="card"><h3>${title}</h3><p>${text}</p></li>`)}</ol>
    </div></section>

    <section class="wrap block split">
      <div><h2 class="heading">Open about what it keeps</h2>
        <p>Contain has to read messages to spot spam, but it never stores what they say. All the code is public under the MIT licence.</p>
        <p><a href="${SOURCE}">Read the source code</a> · <a href="${ROOT}/privacy">Read the privacy page</a></p></div>
      <ul class="ticks"><li>Hashes and metadata only</li><li>Deleted after 30 days by default</li><li>No Administrator permission</li><li>No tracking or analytics on this site</li></ul>
    </section>

    <section id="faq" class="wrap block faqs">
      <h2 class="heading">Questions</h2>
      <div class="faq">${FAQ.map(([question, answer]) => html`<details><summary>${question}</summary><p>${answer}</p></details>`)}</div>
    </section>

    <section class="wrap"><div class="closing">
      <h2>Already have Contain in your server?</h2>
      <p>Change how it protects the servers you own or administer.</p>
      ${actions}
    </div></section>`, {
    user,
    layout: "landing",
    canonical: "",
    description: "Contain is a Discord bot that stops scam waves from hacked accounts: it times them out, cleans up and alerts your moderators.",
  });
}
