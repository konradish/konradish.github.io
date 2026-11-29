---
title: "I'm Finally Able to Run Linux Because of AI"
author: konrad
published: 2026-10-17T12:00:00Z
excerpt: "I've tried Linux before and given up every time. This time AI handles the blockers, and things I'd given up on long ago are unlocked."
tags: ["Linux", "Claude Code", "AI Workflows"]
tables: dialogue
---
<p>I&rsquo;m finally able to run Linux because of AI.</p>
<p>I&rsquo;ve tried Linux before, and I failed to stick with it. Every time, I would have hit the blockers below, one after another, and given up.</p>
<p>Now I run it on my main computer, and the blockers get handled for me.</p>
<h2 id="my-old-pc">My old PC</h2>
<p>I just brought my old PC back: a Threadripper with an RTX 2080 that had been sitting in a closet.</p>
<p>I have a network KVM, a little box that shows another computer&rsquo;s screen and keyboard in a browser tab, all the way down to the BIOS. Claude Code drove it through the Claude Chrome extension: it read the screen and pressed the keys.</p>
<ul>
<li>It upgraded the old install from Debian 11 to Debian 13, in place.</li>
<li>Through the KVM, it fixed my memory setup in the BIOS. I&rsquo;d tried turning on the rated memory profile myself once, and the machine went to a black screen. Claude found the one extra timing setting that made all four sticks run at their rated speed, and memory reads went from about 26 to 40 GB per second.</li>
<li>When it typed through the KVM, the Shift key got dropped, so <code>:</code> came out as <code>;</code>. In a root shell that&rsquo;s dangerous. It worked that out and switched to pasting through the KVM&rsquo;s clipboard tool instead.</li>
</ul>
<p>That PC now runs local AI models for my main computer.</p>
<p>These were things I&rsquo;d given up on long ago because of all the blockers. Now it&rsquo;s purely automated.</p>
<h2 id="electronics">Electronics</h2>
<p>I took pictures of all the electronics I have lying around and handed them over. Claude Code worked out what each part was, and then started using them.</p>
<ul>
<li><strong>A one-inch OLED screen</strong> got set up and now plays animations: a bouncing ball and a clock.</li>
<li><strong>An ATtiny85</strong>, a tiny 8-pin chip, got flashed to blink an LED. That took using an Arduino Uno as the programmer, which needed a capacitor on the Uno&rsquo;s reset pin.</li>
<li><strong>I don&rsquo;t really know how capacitors work.</strong> So Opus made me an instructional video in the style of 3Blue1Brown, using Manim (the animation library 3Blue1Brown created), narrated by a text-to-speech model running locally on my computer. It runs about ten and a half minutes: resistors, capacitors, pull-ups, RC circuits. It ends on the Arduino&rsquo;s reset circuit, the same one I&rsquo;d needed that capacitor for.</li>
</ul>
<h3 id="the-lightning-detector">The lightning detector</h3>
<p>Every lightning strike gives off a radio pulse, a small EMP. I ended up with a detector for it, an Arduino with a six-foot wire and three resistors, checked against a weather satellite. Almost none of that was my idea.</p>
<p>It started with one line from me, late at night, in the middle of asking about other things: &ldquo;I think there&rsquo;s a storm coming tonight maybe, or maybe not, if you can check and tell me if that RF reciever can run overnight and record lightning strikes.&rdquo;</p>
<p>Here&rsquo;s what I said, and what Claude decided:</p>
<table>
<thead>
<tr>
<th>What I said</th>
<th>What Claude decided</th>
</tr>
</thead>
<tbody>
<tr>
<td>&rdquo;&hellip;if that RF reciever can run overnight and record lightning strikes&rdquo;</td>
<td>Not that receiver. It listens at 2.4 GHz, where lightning is nearly silent. Lightning is loudest at a few thousand cycles per second, low enough for a bare wire on the Uno&rsquo;s analog pin to hear. It picked three resistors from the Radio Shack packs in my photos, and added a heartbeat every 10 seconds, so a quiet night couldn&rsquo;t be mistaken for a dead logger. The sketch was written and compiled before I answered.</td>
</tr>
<tr>
<td>&ldquo;You want me to find a long wire for the antenna?&rdquo;</td>
<td>Which wire: the red spool in one of my photos, with the end scraped bare, because it&rsquo;s probably coated. And where it goes: up the wall, away from the PC and the monitors.</td>
</tr>
<tr>
<td>&ldquo;erm could you ascii art what I need to do?&rdquo;</td>
<td>A wiring diagram. Then it flashed the Uno and set the logger up to keep running after I closed the terminal.</td>
</tr>
<tr>
<td>&ldquo;flikcked the light&rdquo;</td>
<td>It didn&rsquo;t trust a reading of zero. When the light switch didn&rsquo;t show up in the log, it designed a two-touch test to tell a quiet switch from a disconnected antenna. Both touches showed, so the rig was alive.</td>
</tr>
<tr>
<td>&ldquo;Done. Going to bed regardless.&rdquo;</td>
<td>It logged all night. In the morning, it checked three airports&rsquo; weather records to confirm there had been no storm, so the quiet log was real.</td>
</tr>
<tr>
<td>&ldquo;I saw flashes&rdquo; (I was out, about two miles from the antenna)</td>
<td>It asked me to note each flash I saw, so it could look for a burst within seconds. Four sightings, four matches.</td>
</tr>
<tr>
<td>&ldquo;Where do you get the lightning map? Why do we have to wait until tomorrow?&rdquo;</td>
<td>There was no reason to wait. It pulled NOAA&rsquo;s GOES-19 satellite data for that evening, 1,828 flashes within 150 km, and lined it up with the log second by second. Then it shifted its own log by random amounts to measure what luck alone would give.</td>
</tr>
<tr>
<td>&ldquo;Could you make some sort of cool HTML artifact um, to show the lightning strikes correlated to the satellite?&rdquo;</td>
<td>A page with a map of every flash, a slider to replay the evening, a timeline, and a table of how far the wire could hear.</td>
</tr>
<tr>
<td>&ldquo;What about those flashes 100 kilometers away? Do you think that those might have just been uh, coincidence?&rdquo;</td>
<td>Yes, they were. It rebuilt the headline around strikes within 25 km: the wire heard 37% of them, against 7 to 10% when the log was shifted, which is chance. The first headline, 84% of bursts matching a flash, was too flattering.</td>
</tr>
</tbody>
</table>
<p>My part was a handful of questions, some fetching of wire, and four texts. The question that changed the result was mine: whether the far-away matches were coincidence.</p>
<h3 id="the-radio">The radio</h3>
<p>At the end of that night I remembered I own an SDR, a USB radio receiver that can tune across most of the radio spectrum. It had been in a drawer for years. Same deal as the lightning detector: short questions from me, and Claude steering.</p>
<table>
<thead>
<tr>
<th>What I said or did</th>
<th>What Claude did</th>
</tr>
</thead>
<tbody>
<tr>
<td>I remembered I have an SDR, and plugged it in.</td>
<td>Within minutes it found a temperature sensor I already own, sitting in a drawer, and heard a plane.</td>
</tr>
<tr>
<td>&ldquo;couldn&rsquo;t you track lightning with the SDR?&rdquo;</td>
<td>Not well: lightning is loudest around 10 kHz, and this dongle can&rsquo;t tune below 52 MHz. It suggested my computer&rsquo;s sound card instead, since that&rsquo;s a receiver for exactly that range.</td>
</tr>
<tr>
<td>&ldquo;also could you look for pager traffic?&rdquo;</td>
<td>It said no. Decoding pages is illegal under US wiretap law, and many carry patient details. It scanned the band to show me it was active, without decoding anything.</td>
</tr>
<tr>
<td>I put the little antenna on top of my monitor.</td>
<td>It measured the result: worse. The background noise jumped about 10 dB. It told me to get it away from screens and toward a window.</td>
</tr>
<tr>
<td>&ldquo;can you scan for signals, off the beaten path? Like non standard stuff?&rdquo;</td>
<td>It swept everything the dongle could reach. First it threw out a dozen peaks as fakes: the dongle hearing its own clock. What was left: the smart-meter network on my street, walkie-talkies, business radios, and air traffic control.</td>
</tr>
<tr>
<td>&ldquo;yeah try reading my meter&rdquo;</td>
<td>Four water meters in two minutes. To find which one was mine, it had me run a bath and watched which reading jumped.</td>
</tr>
<tr>
<td>&ldquo;Can we record voice chatter across all the non standard bands like walkie talkies all night?&rdquo;</td>
<td>It built a scanner that hops across 37 channels and records anything that lights up. The first night it piled up 42 GB of audio from one channel that never went quiet, and took my terminal down with it. It capped the clips and gave the scanner a hard memory limit.</td>
</tr>
<tr>
<td>&ldquo;let&rsquo;s spawn opus subagents to analyze each set&rdquo; (that one was my idea)</td>
<td>Seven analysts, one per mystery signal. Two were machines checking in every 8 and every 64 seconds, like clockwork.</td>
</tr>
<tr>
<td></td>
<td>It decided the antenna was the bottleneck and picked the gear: a dipole antenna kit and a 10-foot USB extension, so the dongle could sit away from the PC. It put them in my cart.</td>
</tr>
<tr>
<td>&ldquo;the antenna you bought doesn&rsquo;t connect to the dongle&rdquo;</td>
<td>It owned the mistake: it hadn&rsquo;t checked which plug my old dongle had. It recommended a new dongle over a $6 adapter. I bought an RTL-SDR Blog V3, which takes the antenna directly.</td>
</tr>
<tr>
<td>&ldquo;let&rsquo;s explore what we can find on the Blog V3 now&rdquo;</td>
<td>A live map of every plane in range. Overnight it logged about 1,350 aircraft, the farthest 80 km out. It also caught pilots talking to DFW Tower and transcribed them: &ldquo;Tower, Bluestreak 5309, visual, 17 left.&rdquo;</td>
</tr>
<tr>
<td></td>
<td>It noticed tire-pressure sensors that kept showing up at my house, all reading about 26 PSI, and told me to check my tires.</td>
</tr>
<tr>
<td>&ldquo;those are my tires, they all said 25 one said 24 on my dash&rdquo;</td>
<td>It built a tire logger. It checks my tires every half hour and warns me if one starts dropping faster than the others, which is the early sign of a nail.</td>
</tr>
</tbody>
</table>
<p>The antenna is in my window now.</p>
<h2 id="what-it-fixed-on-my-main-computer">What it fixed on my main computer</h2>
<ul>
<li><strong>The switch itself.</strong> Which slot the new drive goes in (read from the motherboard manual), how to keep Secure Boot on with the NVIDIA driver, and why Debian stable over a rolling release.</li>
<li><strong>Moving off Windows.</strong> 140 old project folders, 162 GB, sorted by a short rulebook into keep, move and drop, and then the old Windows disk images deleted.</li>
<li><strong>Video.</strong> On NVIDIA with Wayland, three separate things were broken. The video player couldn&rsquo;t start OpenGL. Chrome silently decoded video on the CPU, because Debian&rsquo;s driver bridge was older than the version Chrome needs. VLC lost its picture entirely. All three causes were found and fixed.</li>
<li><strong>The KVM switch.</strong> When I switch the KVM to my work laptop, the main monitor turns off, and it comes back when I switch home. The trigger is the USB mic behind the KVM appearing and disappearing.</li>
<li><strong>Speakers going silent after some reboots.</strong> The login screen&rsquo;s sound service and mine raced for the sound card at boot, and the loser quietly dropped an output.</li>
<li><strong>Guitar Pro 8</strong>, a Windows app, running under Wine in its own sandbox.</li>
<li><strong>Window control on Wayland.</strong> The old X11 tools can&rsquo;t see windows on Wayland, so it worked out KDE&rsquo;s own scripting interface instead.</li>
<li><strong>The desktop eating memory.</strong> The desktop shell grew to 4.5 GB. The cause was the wallpaper slideshow, a known KDE bug.</li>
<li><strong>Bluetooth.</strong> My chair speaker&rsquo;s receiver was invisible to the PC. That one is a known Intel bug, diagnosed but not fixed.</li>
<li><strong>Slow startup.</strong> Boot time, terminal launch and Claude Code launch, each measured and then sped up.</li>
<li><strong>Local models.</strong> A 27-billion-parameter model fits and runs on my 16 GB graphics card on bare-metal Linux.</li>
</ul>
<h2 id="it-broke-things-too">It broke things too</h2>
<ul>
<li><strong>A hard freeze.</strong> One session set up encrypted swap on a loop device, which is a known kernel deadlock, and the machine froze hard later that day. It went back to a plain swap file.</li>
<li><strong>Local models silently on the CPU.</strong> Another session reloaded Docker, which quietly took the GPU away from running containers. A model &ldquo;loaded fine&rdquo; and then ran at 4 tokens a second. The fix that stuck was changing how Docker hands the GPU to containers.</li>
</ul>
<h2 id="unlocked">Unlocked</h2>
<p>This is unlocking my ability to do things. It feels like magic. All of these were out of reach for so long, because of time and endurance, or laziness, and now they&rsquo;re unlocked.</p>
<p>I still don&rsquo;t understand how capacitors work.</p>
