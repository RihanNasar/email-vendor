"""
Test IMAP connection to Gmail
"""
import imaplib
import os

email = "mrihannasar@gmail.com"
password = "dimd uuhj prpj tfbt"  # Your app password
imap_server = "imap.gmail.com"
port = 993

print(f"Testing connection to {imap_server}:{port}...")
print(f"Email: {email}")

try:
    # Try connecting
    mail = imaplib.IMAP4_SSL(imap_server, port)
    print("✓ Connected to IMAP server")
    
    # Try logging in
    mail.login(email, password)
    print("✓ Login successful")
    
    # List mailboxes
    status, mailboxes = mail.list()
    print(f"✓ Found {len(mailboxes)} mailboxes")
    
    mail.logout()
    print("\n✅ IMAP connection test PASSED!")
    
except Exception as e:
    print(f"\n❌ IMAP connection test FAILED!")
    print(f"Error: {e}")
    print("\nPossible fixes:")
    print("1. Check your internet connection")
    print("2. Verify the app password is correct")
    print("3. Check if firewall is blocking port 993")
    print("4. Try disabling VPN if using one")
