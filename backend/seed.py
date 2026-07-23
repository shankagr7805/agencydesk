"""Seed data for local development / grading.

Creates two agencies with staff, clients, projects, tasks (mixed
internal/client-visible), comments, a file attachment, time entries, a
pending invite, and -- deliberately -- a person who is simultaneously an
agency_member at one agency and a client_user at the other, to make the
"one person, two agencies" edge case visible without any extra steps.

Run with the OWNER database URL (this bypasses RLS by design -- seeding is
an administrative operation, exactly like a migration):

    DATABASE_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/agencydesk \
        ./venv/bin/python seed.py
"""
import os
import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import create_engine, text

from app.auth import hash_password, new_invite_token
from app.config import settings

PW = "Passw0rd!"

engine = create_engine(settings.database_url, future=True)


def uid():
    return str(uuid.uuid4())


def run_seed(target_engine):
    with target_engine.begin() as db:
        print("Wiping existing data...")
        for t in ["audit_log", "invites", "time_entries", "file_attachments", "comments",
                  "tasks", "project_members", "projects", "client_contacts", "clients",
                  "memberships", "users", "agencies"]:
            db.execute(text(f"DELETE FROM {t}"))

        # ---- Agency 1: Nova Digital ----------------------------------
        nova_id, acme_id, initron_id = uid(), uid(), uid()
        alice_id, bob_id, ivy_id, grace_id = uid(), uid(), uid(), uid()
        alice_mem, bob_mem, ivy_mem = uid(), uid(), uid()

        db.execute(text("INSERT INTO agencies (id, name, slug) VALUES (:i,:n,:s)"),
                   {"i": nova_id, "n": "Nova Digital", "s": "nova-digital"})

        for uid_, email, name in [
            (alice_id, "alice@nova.test", "Alice Chen"),
            (bob_id, "bob@nova.test", "Bob Ramirez"),
            (ivy_id, "ivy@nova.test", "Ivy Torres"),
        ]:
            db.execute(text("INSERT INTO users (id, email, password_hash, name) VALUES (:i,:e,:p,:n)"),
                       {"i": uid_, "e": email, "p": hash_password(PW), "n": name})

        db.execute(text("INSERT INTO memberships (id,user_id,agency_id,role,status) VALUES (:i,:u,:a,'agency_admin','active')"),
                   {"i": alice_mem, "u": alice_id, "a": nova_id})
        db.execute(text("INSERT INTO memberships (id,user_id,agency_id,role,status) VALUES (:i,:u,:a,'agency_member','active')"),
                   {"i": bob_mem, "u": bob_id, "a": nova_id})
        # Ivy: agency_member who is about to be removed mid-task (seeded pre-removed
        # so the needs_reassignment edge case is visible immediately, no extra clicks).
        db.execute(text("INSERT INTO memberships (id,user_id,agency_id,role,status) VALUES (:i,:u,:a,'agency_member','removed')"),
                   {"i": ivy_mem, "u": ivy_id, "a": nova_id})

        db.execute(text("INSERT INTO clients (id, agency_id, name) VALUES (:i,:a,:n)"),
                   {"i": acme_id, "a": nova_id, "n": "Acme Corp"})
        db.execute(text("INSERT INTO clients (id, agency_id, name) VALUES (:i,:a,:n)"),
                   {"i": initron_id, "a": nova_id, "n": "Initron LLC"})

        # Frank: a freelance client contact who will ALSO be a client contact
        # at Agency 2 -- same person, two different agencies, two different
        # client relationships.
        frank_id = uid()
        db.execute(text("INSERT INTO users (id, email, password_hash, name) VALUES (:i,:e,:p,:n)"),
                   {"i": frank_id, "e": "frank@freelance.test", "p": hash_password(PW), "n": "Frank Osei"})
        db.execute(text("INSERT INTO client_contacts (id,user_id,client_id,status) VALUES (:i,:u,:c,'active')"),
                   {"i": uid(), "u": frank_id, "c": acme_id})

        proj1_id = uid()
        db.execute(text("INSERT INTO projects (id, agency_id, client_id, name, description) VALUES (:i,:a,:c,:n,:d)"),
                   {"i": proj1_id, "a": nova_id, "c": acme_id, "n": "Acme Website Redesign",
                    "d": "Full marketing site redesign, launch target Q3."})
        db.execute(text("INSERT INTO project_members (id, agency_id, project_id, membership_id) VALUES (:i,:a,:p,:m)"),
                   {"i": uid(), "a": nova_id, "p": proj1_id, "m": bob_mem})

        # tasks: mixed visibility, statuses, one already needing reassignment
        t1, t2, t3, t4 = uid(), uid(), uid(), uid()
        db.execute(text("""INSERT INTO tasks (id,agency_id,project_id,title,description,status,priority,
                            visibility,assignee_membership_id,due_date)
                            VALUES (:i,:a,:p,:t,:d,'in_progress','high','client_visible',:asg,:due)"""),
                   {"i": t1, "a": nova_id, "p": proj1_id, "t": "Homepage hero redesign",
                    "d": "New hero section with updated brand messaging.", "asg": bob_mem,
                    "due": date.today() + timedelta(days=10)})
        db.execute(text("""INSERT INTO tasks (id,agency_id,project_id,title,description,status,priority,
                            visibility,assignee_membership_id,due_date)
                            VALUES (:i,:a,:p,:t,:d,'todo','urgent','internal',:asg,:due)"""),
                   {"i": t2, "a": nova_id, "p": proj1_id, "t": "Renegotiate hosting contract",
                    "d": "Current AWS spend is 40% over budget, agency-only concern.", "asg": alice_mem,
                    "due": date.today() + timedelta(days=3)})
        db.execute(text("""INSERT INTO tasks (id,agency_id,project_id,title,description,status,priority,
                            visibility,assignee_membership_id,due_date,needs_reassignment)
                            VALUES (:i,:a,:p,:t,:d,'in_progress','medium','client_visible',NULL,:due,true)"""),
                   {"i": t3, "a": nova_id, "p": proj1_id, "t": "Checkout flow QA pass",
                    "d": "Was assigned to Ivy, who has since been removed from the team.",
                    "due": date.today() + timedelta(days=5)})
        db.execute(text("""INSERT INTO tasks (id,agency_id,project_id,title,description,status,priority,
                            visibility,assignee_membership_id,due_date)
                            VALUES (:i,:a,:p,:t,:d,'done','low','client_visible',:asg,:due)"""),
                   {"i": t4, "a": nova_id, "p": proj1_id, "t": "Logo file handoff",
                    "d": "Deliver final logo package in SVG + PNG.", "asg": bob_mem,
                    "due": date.today() - timedelta(days=2)})

        db.execute(text("""INSERT INTO comments (id,agency_id,task_id,author_user_id,author_type,body,visibility)
                            VALUES (:i,:a,:t,:u,'staff',:b,'internal')"""),
                   {"i": uid(), "a": nova_id, "t": t1, "u": bob_id,
                    "b": "Waiting on brand guidelines PDF from Alice before finishing this."})
        db.execute(text("""INSERT INTO comments (id,agency_id,task_id,author_user_id,author_type,body,visibility)
                            VALUES (:i,:a,:t,:u,'staff',:b,'client_visible')"""),
                   {"i": uid(), "a": nova_id, "t": t1, "u": bob_id,
                    "b": "First draft of the new hero section is up for review -- take a look!"})
        db.execute(text("""INSERT INTO comments (id,agency_id,task_id,author_user_id,author_type,body,visibility)
                            VALUES (:i,:a,:t,:u,'client',:b,'client_visible')"""),
                   {"i": uid(), "a": nova_id, "t": t1, "u": frank_id,
                    "b": "Looks great, can we make the headline a bit larger?"})

        db.execute(text("""INSERT INTO time_entries (id,agency_id,task_id,membership_id,duration_minutes,note,entry_date)
                            VALUES (:i,:a,:t,:m,:d,:n,:dt)"""),
                   {"i": uid(), "a": nova_id, "t": t1, "m": bob_mem, "d": 180,
                    "n": "Hero layout + responsive breakpoints", "dt": date.today() - timedelta(days=1)})
        db.execute(text("""INSERT INTO time_entries (id,agency_id,task_id,membership_id,duration_minutes,note,entry_date)
                            VALUES (:i,:a,:t,:m,:d,:n,:dt)"""),
                   {"i": uid(), "a": nova_id, "t": t2, "m": alice_mem, "d": 45,
                    "n": "Call with AWS account rep", "dt": date.today()})

        os.makedirs(settings.upload_dir, exist_ok=True)
        sample_path = os.path.join(settings.upload_dir, "seed_brand_guidelines.txt")
        with open(sample_path, "w") as f:
            f.write("Nova Digital x Acme Corp -- sample brand guidelines placeholder file.\n")
        db.execute(text("""INSERT INTO file_attachments
                            (id,agency_id,task_id,uploaded_by_user_id,uploaded_by_type,filename,storage_path,
                             visibility,status)
                            VALUES (:i,:a,:t,:u,'staff',:fn,:sp,'client_visible','pending')"""),
                   {"i": uid(), "a": nova_id, "t": t1, "u": bob_id, "fn": "brand_guidelines.txt", "sp": sample_path})

        db.execute(text("""INSERT INTO invites (id,agency_id,email,role,client_id,token,status,invited_by_user_id,expires_at)
                            VALUES (:i,:a,:e,'agency_member',NULL,:tok,'pending',:by,:exp)"""),
                   {"i": uid(), "a": nova_id, "e": "grace@nova.test", "tok": new_invite_token(),
                    "by": alice_id, "exp": datetime.now(timezone.utc) + timedelta(hours=72)})

        # ---- Agency 2: Bright Studio -----------------------------------
        bright_id, globex_id, initech_id = uid(), uid(), uid()
        carol_id, dave_id = uid(), uid()
        carol_mem, dave_mem, bob_mem_bright = uid(), uid(), uid()

        db.execute(text("INSERT INTO agencies (id, name, slug) VALUES (:i,:n,:s)"),
                   {"i": bright_id, "n": "Bright Studio", "s": "bright-studio"})

        for uid_, email, name in [(carol_id, "carol@bright.test", "Carol Nguyen"),
                                   (dave_id, "dave@bright.test", "Dave Patel")]:
            db.execute(text("INSERT INTO users (id, email, password_hash, name) VALUES (:i,:e,:p,:n)"),
                       {"i": uid_, "e": email, "p": hash_password(PW), "n": name})

        db.execute(text("INSERT INTO memberships (id,user_id,agency_id,role,status) VALUES (:i,:u,:a,'agency_admin','active')"),
                   {"i": carol_mem, "u": carol_id, "a": bright_id})
        db.execute(text("INSERT INTO memberships (id,user_id,agency_id,role,status) VALUES (:i,:u,:a,'agency_member','active')"),
                   {"i": dave_mem, "u": dave_id, "a": bright_id})

        db.execute(text("INSERT INTO clients (id, agency_id, name) VALUES (:i,:a,:n)"),
                   {"i": globex_id, "a": bright_id, "n": "Globex Inc"})
        db.execute(text("INSERT INTO clients (id, agency_id, name) VALUES (:i,:a,:n)"),
                   {"i": initech_id, "a": bright_id, "n": "Initech"})

        # *** Cross-tenant identity edge case ***
        # bob@nova.test is an agency_member at Nova Digital (above) AND a
        # client_user contact for Globex Inc at Bright Studio -- same
        # `users` row, two completely different roles at two different
        # agencies, selected at login time via /auth/login-as.
        db.execute(text("INSERT INTO client_contacts (id,user_id,client_id,status) VALUES (:i,:u,:c,'active')"),
                   {"i": uid(), "u": bob_id, "c": globex_id})
        # frank@freelance.test is a client_user at Acme Corp (Nova Digital,
        # above) AND at Initech (Bright Studio) -- a person can be a client
        # contact for two different agencies at once.
        db.execute(text("INSERT INTO client_contacts (id,user_id,client_id,status) VALUES (:i,:u,:c,'active')"),
                   {"i": uid(), "u": frank_id, "c": initech_id})

        proj2_id = uid()
        db.execute(text("INSERT INTO projects (id, agency_id, client_id, name, description) VALUES (:i,:a,:c,:n,:d)"),
                   {"i": proj2_id, "a": bright_id, "c": globex_id, "n": "Globex Rebrand",
                    "d": "Full rebrand: logo, palette, brand guidelines."})
        db.execute(text("INSERT INTO project_members (id, agency_id, project_id, membership_id) VALUES (:i,:a,:p,:m)"),
                   {"i": uid(), "a": bright_id, "p": proj2_id, "m": dave_mem})

        t5, t6, t7 = uid(), uid(), uid()
        db.execute(text("""INSERT INTO tasks (id,agency_id,project_id,title,description,status,priority,
                            visibility,assignee_membership_id,due_date)
                            VALUES (:i,:a,:p,:t,:d,'in_review','high','client_visible',:asg,:due)"""),
                   {"i": t5, "a": bright_id, "p": proj2_id, "t": "New logo concepts",
                    "d": "Three initial directions for review.", "asg": dave_mem,
                    "due": date.today() + timedelta(days=7)})
        db.execute(text("""INSERT INTO tasks (id,agency_id,project_id,title,description,status,priority,
                            visibility,assignee_membership_id,due_date)
                            VALUES (:i,:a,:p,:t,:d,'todo','medium','internal',:asg,:due)"""),
                   {"i": t6, "a": bright_id, "p": proj2_id, "t": "Internal retro on client feedback process",
                    "d": "Agency-only note, not for client eyes.", "asg": carol_mem,
                    "due": date.today() + timedelta(days=14)})
        db.execute(text("""INSERT INTO tasks (id,agency_id,project_id,title,description,status,priority,
                            visibility,assignee_membership_id,due_date)
                            VALUES (:i,:a,:p,:t,:d,'todo','low','client_visible',:asg,:due)"""),
                   {"i": t7, "a": bright_id, "p": proj2_id, "t": "Draft brand voice guide",
                    "d": "Tone, vocabulary, do/don't examples.", "asg": dave_mem,
                    "due": date.today() + timedelta(days=20)})

        db.execute(text("""INSERT INTO comments (id,agency_id,task_id,author_user_id,author_type,body,visibility)
                            VALUES (:i,:a,:t,:u,'client',:b,'client_visible')"""),
                   {"i": uid(), "a": bright_id, "t": t5, "u": bob_id,
                    "b": "Direction 2 feels closest to what we discussed -- can we see it in color?"})
        db.execute(text("""INSERT INTO time_entries (id,agency_id,task_id,membership_id,duration_minutes,note,entry_date)
                            VALUES (:i,:a,:t,:m,:d,:n,:dt)"""),
                   {"i": uid(), "a": bright_id, "t": t5, "m": dave_mem, "d": 240,
                    "n": "Concept sketches + digitizing", "dt": date.today() - timedelta(days=2)})

        proj3_id = uid()
        db.execute(text("INSERT INTO projects (id, agency_id, client_id, name, description) VALUES (:i,:a,:c,:n,:d)"),
                   {"i": proj3_id, "a": bright_id, "c": initech_id, "n": "Initech Landing Page",
                    "d": "New product landing page for the Q3 launch."})
        db.execute(text("INSERT INTO project_members (id, agency_id, project_id, membership_id) VALUES (:i,:a,:p,:m)"),
                   {"i": uid(), "a": bright_id, "p": proj3_id, "m": dave_mem})
        db.execute(text("""INSERT INTO tasks (id,agency_id,project_id,title,description,status,priority,
                            visibility,assignee_membership_id,due_date)
                            VALUES (:i,:a,:p,:t,:d,'todo','medium','client_visible',:asg,:due)"""),
                   {"i": uid(), "a": bright_id, "p": proj3_id, "t": "Wireframe landing page",
                    "d": "First-pass wireframes for stakeholder review.", "asg": dave_mem,
                    "due": date.today() + timedelta(days=12)})

        db.execute(text("""INSERT INTO invites (id,agency_id,email,role,client_id,token,status,invited_by_user_id,expires_at)
                            VALUES (:i,:a,:e,'client_user',:c,:tok,'pending',:by,:exp)"""),
                   {"i": uid(), "a": bright_id, "e": "heidi@initech.test", "c": initech_id, "tok": new_invite_token(),
                    "by": carol_id, "exp": datetime.now(timezone.utc) + timedelta(hours=72)})

        print("Seed complete.")
        result = {
            "nova_id": nova_id, "acme_id": acme_id, "initron_id": initron_id,
            "alice_id": alice_id, "bob_id": bob_id, "ivy_id": ivy_id, "frank_id": frank_id,
            "alice_mem": alice_mem, "bob_mem": bob_mem, "ivy_mem": ivy_mem,
            "proj1_id": proj1_id, "t1": t1, "t2": t2, "t3": t3, "t4": t4,
            "bright_id": bright_id, "globex_id": globex_id, "initech_id": initech_id,
            "carol_id": carol_id, "dave_id": dave_id, "carol_mem": carol_mem, "dave_mem": dave_mem,
            "proj2_id": proj2_id, "t5": t5, "t6": t6, "t7": t7, "proj3_id": proj3_id,
            "password": PW,
        }
    return result


def main():
    result = run_seed(engine)
    print(f"""
Login credentials (password for everyone: {PW})
--------------------------------------------------------------
  alice@nova.test    agency_admin  @ Nova Digital
  bob@nova.test       agency_member @ Nova Digital
                       client_user  @ Bright Studio / Globex Inc   <- cross-tenant identity demo
  ivy@nova.test        REMOVED agency_member @ Nova Digital (task '{result["t3"]}' needs reassignment)
  frank@freelance.test client_user  @ Nova Digital / Acme Corp
                       client_user  @ Bright Studio / Initech      <- cross-tenant identity demo

  carol@bright.test   agency_admin  @ Bright Studio
  dave@bright.test    agency_member @ Bright Studio

Pending invites:
  grace@nova.test    -> agency_member @ Nova Digital
  heidi@initech.test -> client_user @ Bright Studio / Initech
""")


if __name__ == "__main__":
    main()
