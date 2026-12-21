# Wildlife Shorts

Select the nature channel and social format. Enable motion and karaoke captions. The changes run in the existing Python renderer. No separate app is required.

## Scene fields at the renderer boundary

    {
      "motion_required": true,
      "motion_prompt": "A single grub falls from the meerkat’s forepaws. The meerkat runs out of frame to the right. Hold on the grub on the ground.",
      "caption_lane": "top",
      "wildlife_label": "AI RECONSTRUCTION"
    }

Use one observable action per generation. Vary the framing between the wide setup, tight reaction, handoff and result. Give the sound its own gap in narration. Verify that the sound begins before the reaction. Keep a clear view of the object across cuts.

* Explicit true or false overrides the motion heuristic. Otherwise reveal, climax, payoff, an end frame or common action verbs reserve a clip. Check the estimate before starting. Missing required video or insufficient motion budget stops the job when motion is enabled.
* Optional end_frame_scene is a zero-based integer in the usable scene list. Only use a matching composition with a supported fal model. Verify asset order after filtering. The ending image and direction affect cache identity.
* For reviewed footage, wildlife_window selects source seconds as [start, stop]. The selected interval is retimed to the shot. wildlife_crop is [zoom, horizontal fraction, vertical fraction] within the available crop travel. Use caption_lane top, middle or bottom. These are renderer inputs. The web editor may omit custom fields.
* The file check cannot judge a swallow, an identity change or the authenticity of audio. Watch the full export muted and with sound. Replace temporary effects with verified, licensed calls before presenting them as animal recordings.

Run python -m unittest test_wildlife_short with project dependencies installed. The provider test uses a mock.
