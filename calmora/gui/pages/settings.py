"""
settings.py - Settings / Profile page   (Figma: "Your settings")
================================================================

LEFT CARD  (Your profile): username, picture or pet avatar, "+ Add profile
           picture", pronouns, appearance Light/Dark, pet avatar, bio
RIGHT CARD (Personal details): names, email, phone, date of birth, gender,
           old/new password, address, country, city, Save

Preferences are saved to the database, so they are still there after a restart.
The appearance switch applies immediately and is saved in the user's profile at
once (no need to press Save), so each user keeps their own theme after a restart.
Profile pictures are COPIED into the app's data folder so the original file can
be moved or deleted without breaking the avatar.
"""

import shutil
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from calmora import config
from calmora.core.permissions import ValidationError
from calmora.core.security import GENDERS, to_display_date
from calmora.core.services.auth_service import PET_AVATARS
from calmora.gui import layout as L
from calmora.gui import theme as T
from calmora.gui import widgets as W
from calmora.gui.app import BasePage


class SettingsPage(BasePage):
    nav_key = None

    def page_title(self):
        return "Your settings"

    def build(self):
        """
        Figma "Your settings" (body y=148..792):
            left   280 wide: "YOUR PROFILE", USERNAME (24 px), "+ Add profile picture",
                   Pronouns, Appearance, Choose Pet Avatar, Bio, "Make this space feel like you."
            right  664 wide: "Personal details" (20 px), fields in 2 columns
                   (Address / Country / City in 3), "Save" (46 tall, text centred)
        Not in the Figma: the round avatar beside the username (shows the profile
        picture / pet avatar), and the account line under Save.
        """
        p = self.s.auth.get_profile(self.session)
        self.profile = p
        row, (left, right) = L.card_row(self.body, (280, 664), 644, None, "settings", grow=True)
        row.pack(fill="x")

        # ------------------------------------------------------------ left card
        L.label(left, "YOUR PROFILE", 11, T.PRIMARY, "bold", 15).pack(fill="x", padx=L.PAD, pady=(28, 0))
        who = ctk.CTkFrame(left, fg_color="transparent")
        who.pack(fill="x", padx=L.PAD, pady=(10, 0))
        picture = W.ImageCache.get(config.avatar_path(p["picture_path"]), (48, 48))
        avatar = p["pet_avatar"].split(" ")[0] if p["pet_avatar"] else p["first_name"][:1]
        ctk.CTkLabel(who, text="" if picture else avatar, image=picture, width=48, height=48, corner_radius=24,
                     fg_color=T.GREEN, text_color=T.PRIMARY, font=T.font(20, "bold")).pack(side="left")
        name = L.label(who, p["username"].upper(), 22, T.TEXT, "bold")
        name.pack(side="left", fill="x", expand=True, padx=(12, 0))
        L.figma_button(left, "+  Add profile picture", self.choose_picture, primary=False, align="center").pack(
            fill="x", padx=L.PAD, pady=(14, 0))
        if p["picture_path"]:
            W.link_button(left, "Remove picture", self.remove_picture, T.MUTED, 12).pack(anchor="w", padx=L.PAD - 2)

        self.fields = {"pronouns": W.Field(left, "Pronouns", "e.g. she/her", value=p["pronouns"])}
        self.fields["pronouns"].pack(fill="x", padx=L.PAD, pady=(14, 0))
        L.label(left, "Appearance", 13, T.TEXT, "bold", 17).pack(fill="x", padx=L.PAD, pady=(14, 8))
        self.appearance = W.Segmented(left, ["Light", "Dark"], command=self.app.set_appearance,
                                      value=ctk.get_appearance_mode(), height=44)
        self.appearance.pack(fill="x", padx=L.PAD)
        self.fields["pet_avatar"] = W.OptionField(left, "Choose Pet Avatar", ["None", *PET_AVATARS],
                                                  p["pet_avatar"] or "None")
        self.fields["pet_avatar"].pack(fill="x", padx=L.PAD, pady=(14, 0))
        self.fields["bio"] = W.TextArea(left, "Bio", 60, p["bio"])
        self.fields["bio"].pack(fill="x", padx=L.PAD, pady=(10, 0))
        L.label(left, "Make this space feel like you.", 12, T.MUTED, height=16).pack(fill="x", padx=L.PAD,
                                                                                pady=(12, L.PAD))

        # ----------------------------------------------------------- right card
        L.label(right, "Personal details", 20, T.TEXT, "bold", 26).pack(fill="x", padx=L.PAD, pady=(28, 4))
        grid = ctk.CTkFrame(right, fg_color="transparent")
        grid.pack(fill="x", padx=L.PAD)
        grid.grid_columnconfigure((0, 1, 2, 3, 4, 5), weight=1, uniform="pd")
        f = self.fields
        f["first_name"] = W.Field(grid, "First Name", "Enter first name", value=p["first_name"])
        f["last_name"] = W.Field(grid, "Last Name", "Enter last name", value=p["last_name"])
        f["email"] = W.Field(grid, "Email address", "example@gmail.com", value=p["email"])
        f["phone"] = W.PhoneField(grid, "Phone Number", p["phone_code"], p["phone"])
        f["date_of_birth"] = W.DateField(grid, "Date of Birth", value=p["date_of_birth"])
        f["gender"] = W.OptionField(grid, "Gender", list(GENDERS), p["gender"])
        f["old_password"] = W.PasswordField(grid, "Old Password", "Current password")
        f["new_password"] = W.PasswordField(grid, "New Password", "Leave blank to keep")
        f["address"] = W.Field(grid, "Address", "Address", value=p["address"])
        f["country"] = W.Field(grid, "Country", "Country", value=p["country"])
        f["city"] = W.Field(grid, "City", "City", value=p["city"])
        layout = [("first_name", 0, 0, 3), ("last_name", 0, 3, 3), ("email", 1, 0, 3), ("phone", 1, 3, 3),
                  ("date_of_birth", 2, 0, 3), ("gender", 2, 3, 3), ("old_password", 3, 0, 3),
                  ("new_password", 3, 3, 3), ("address", 4, 0, 2), ("country", 4, 2, 2), ("city", 4, 4, 2)]
        for name, r, c, span in layout:          # 16 px between columns (Figma), 12 px between rows
            f[name].grid(row=r, column=c, columnspan=span, sticky="new", pady=(12, 0),
                         padx=(0 if c == 0 else 8, 0 if c + span == 6 else 8))
        L.figma_button(right, "Save", self.save, align="center").pack(fill="x", padx=L.PAD, pady=(18, 0))
        L.label(right, f"Account type: {p['role']}  ·  Member since {to_display_date(p['created_at'][:10])}", 12,
                T.MUTED, height=16).pack(fill="x", padx=L.PAD, pady=(12, L.PAD))

    # ------------------------------------------------------------------ save
    def save(self):
        f = self.fields
        data = {name: f[name].get() for name in ("first_name", "last_name", "email", "phone", "date_of_birth",
                                                 "gender", "pronouns", "bio", "address", "country", "city")}
        data["phone_code"] = f["phone"].code
        data["pet_avatar"] = "" if f["pet_avatar"].get() == "None" else f["pet_avatar"].get()
        data["appearance"] = ctk.get_appearance_mode()
        for field in f.values():
            field.clear_error()
        try:
            if f["new_password"].get() or f["old_password"].get():
                self.s.auth.change_password(self.session, f["old_password"].get(), f["new_password"].get())
            session = self.s.auth.update_profile(self.session, data)
        except ValidationError as problem:
            W.show_validation(problem, f, self)
            return
        self.app.update_session(session)
        W.info("Saved", "Your settings have been saved.", self)
        self.app.show("settings")

    def choose_picture(self):
        path = filedialog.askopenfilename(parent=self, title="Choose a profile picture",
                                          filetypes=[("Images", "*.png *.jpg *.jpeg *.gif")])
        if not path:
            return
        config.AVATAR_DIR.mkdir(parents=True, exist_ok=True)
        target = config.AVATAR_DIR / f"user_{self.session.user_id}{Path(path).suffix.lower()}"
        try:
            shutil.copyfile(path, target)
        except OSError as problem:
            W.error("Picture", f"Couldn't copy that picture: {problem}", self)
            return
        W.ImageCache.forget(target)
        if W.ImageCache.get(target) is None:
            W.error("Picture", "That file couldn't be opened as an image.", self)
            return
        # store only the file name, so the data folder still works on another computer
        self.s.auth.update_profile(self.session, {"picture_path": target.name})
        self.app.show("settings")

    def remove_picture(self):
        W.ImageCache.forget(config.avatar_path(self.profile["picture_path"]))
        self.s.auth.update_profile(self.session, {"picture_path": ""})
        self.app.show("settings")
