import dropbox
from dropbox import DropboxOAuth2FlowNoRedirect
from dropbox.exceptions import ApiError
import glob
from io import BytesIO
import macos_tags
import os
import pandas as pd
from PIL import Image, ImageTk
from tkinter import Tk, filedialog, Toplevel, Button, Scrollbar, ttk, Label
import tkinter.simpledialog as simpledialog
import re
import unicodedata
import webbrowser
import json
import time
import sys

# Your Dropbox app credentials
APP_KEY = "YOUR_APP_KEY"  # Replace with your Dropbox App Key
APP_SECRET = "YOUR_APP_SECRET"  # Replace with your Dropbox App Secret
TOKEN_FILE = os.path.expanduser("~/.dropbox_tokens.json")  # Store tokens in user's home directory

def get_dropbox_client():
    """
    Handles Dropbox authentication using OAuth2 flow.
    Returns an authenticated Dropbox client.
    """
    # Check for saved tokens
    if os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE, 'r') as f:
            try:
                token_data = json.load(f)
                
                # Check if access token is still valid
                if token_data.get('expires_at', 0) > time.time():
                    print("Using existing access token")
                    return dropbox.Dropbox(token_data['access_token'])
                
                # Try to refresh token
                if 'refresh_token' in token_data:
                    try:
                        print("Refreshing access token...")
                        dbx = dropbox.Dropbox(
                            oauth2_refresh_token=token_data['refresh_token'],
                            app_key=APP_KEY,
                            app_secret=APP_SECRET
                        )
                        
                        # Save new access token
                        token_data['access_token'] = dbx._oauth2_access_token
                        token_data['expires_at'] = time.time() + 14400  # Typical 4-hour expiry
                        
                        with open(TOKEN_FILE, 'w') as f:
                            json.dump(token_data, f)
                        
                        print("Token refreshed successfully")
                        return dbx
                    except Exception as e:
                        print(f"Error refreshing token: {e}")
            except json.JSONDecodeError:
                print("Token file is corrupted, starting new authentication")
    
    # Start the OAuth2 flow
    flow = DropboxOAuth2FlowNoRedirect(APP_KEY, APP_SECRET, token_access_type='offline')
    authorize_url = flow.start()
    
    # Display instructions to the user
    message = (
        "1. A web page will open. Click 'Allow' to authorize this app.\n"
        "2. Copy the authorization code from the browser.\n"
        "3. Paste it in the dialog box that appears next."
    )
    
    # Show instruction dialog
    root = Tk()
    root.withdraw()
    dialog = Toplevel(root)
    dialog.title("Dropbox Authorization")
    Label(dialog, text=message, padx=20, pady=20).pack()
    Button(dialog, text="Open Authorization Page", 
           command=lambda: webbrowser.open(authorize_url)).pack(pady=10)
    Button(dialog, text="Continue", command=dialog.destroy).pack(pady=10)
    dialog.wait_window()
    
    # Get the authorization code
    auth_code = simpledialog.askstring("Dropbox Authorization", "Enter the authorization code:")
    root.destroy()
    
    if not auth_code:
        print("Authorization canceled. Exiting.")
        return None
    
    # Finish the OAuth flow
    try:
        oauth_result = flow.finish(auth_code)
        
        # Save tokens for future use
        token_data = {
            'access_token': oauth_result.access_token,
            'refresh_token': oauth_result.refresh_token,
            'expires_at': time.time() + oauth_result.expires_in
        }
        
        os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
        with open(TOKEN_FILE, 'w') as f:
            json.dump(token_data, f)
        
        print("Authentication successful!")
        return dropbox.Dropbox(oauth_result.access_token)
    
    except Exception as e:
        print(f"Authentication error: {e}")
        return None

def get_resource_path(relative_path):
    """ Get absolute path to resource, works for development and PyInstaller """
    if hasattr(sys, '_MEIPASS'):  # PyInstaller temp directory
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)

# Update image paths with the instructions:
image1_path = get_resource_path("images/step1.jpg")
image2_path = get_resource_path("images/step2.jpg")
image3_path = get_resource_path("images/step3.jpg")


def show_image_window(image_path, message):
    """Display a window with a message and an image, resizing the image to a fixed width while maintaining its aspect ratio."""
    window = Toplevel()
    window.title("Step 1")

    # Load image using PIL
    img = Image.open(image_path)

    # Calculate the new image dimensions to maintain aspect ratio
    fixed_width = 800
    aspect_ratio = img.height / img.width
    new_height = int(fixed_width * aspect_ratio)  # Compute height based on aspect ratio
    img = img.resize((fixed_width, new_height))  # Resize image

    img_tk = ImageTk.PhotoImage(img)

    # Adjust the window's size to fit the image size with padding for message and button
    window.geometry(f"{fixed_width + 20}x{new_height + 120}")  # Add extra pixels for message/button

    # Display the message above the image
    message_label = Label(window, text=message, font=("Arial", 14), wraplength=fixed_width, justify="center")
    message_label.pack(pady=10)

    # Display the image
    label = Label(window, image=img_tk)
    label.image = img_tk  # Keep a reference to avoid garbage collection
    label.pack()

    # Add a button to close the window and proceed
    Button(window, text="Continue", command=window.destroy).pack(pady=10)

    # Wait for the window to be closed
    window.wait_window()
   



def select_folder(title):
    root = Tk()
    root.withdraw()  # Hide the main tkinter window
    folder_path = filedialog.askdirectory(title=title)
    root.destroy()
    return folder_path


    
def get_finder_tags(folder):
    files_list = glob.glob(f"{folder}/*.[Jj][Pp][Gg]")
    return {os.path.basename(picture): [tag.name for tag in macos_tags.get_all(picture)] for picture in files_list}

def create_dropbox_folder(dbx, path):
    try:
        dbx.files_create_folder(path=path)
        print("Folder created successfully.")
    except ApiError as e:
        if (isinstance(e.error, dropbox.files.CreateFolderError) and 
                e.error.get_path().is_conflict()):
            print("The folder already exists.")
        else:
            raise

def upload_file(dbx, local_path, remote_path):
    try:
        dbx.files_get_metadata(remote_path)
        print(f"{os.path.basename(local_path)} already exists. Skipping upload.")
    except ApiError as e:
        if e.error.is_path() and e.error.get_path().is_not_found():
            with open(local_path, 'rb') as f:
                dbx.files_upload(f.read(), remote_path)
                print(f"Uploaded {os.path.basename(local_path)}")
        else:
            raise
            
def normalize_tag(tag):
    # Remove accents and normalize to ASCII
    normalized_tag = ''.join(
        c for c in unicodedata.normalize('NFD', tag)
        if unicodedata.category(c) != 'Mn'
    )
    # Replace invalid characters with underscores and truncate to 32 characters
    sanitized_tag = re.sub(r'[^a-zA-Z0-9_]', '_', normalized_tag)[:32]
    return sanitized_tag

def add_tags_to_file(dbx, file_path, tags):
    for tag in tags:
        sanitized_tag = normalize_tag(tag)
        print(f"Adding sanitized tag '{sanitized_tag}' from  '{tag}' to {file_path}")
        try:
            dbx.files_tags_add(path=file_path, tag_text=sanitized_tag)
        except Exception as e:
            print(f"Failed to add tag '{sanitized_tag}' to {file_path}: {e}")

def generate_and_upload_excel(dbx, tags_dict, dropbox_path):
    data = [(tag, "#"+normalize_tag(tag)) for _, tags in tags_dict.items() for tag in tags]
    
    # Create DataFrame
    df_tags_map = pd.DataFrame(data, columns=['jugador', 'tag'])
    
    # Remove duplicates
    df_tags_map = df_tags_map.drop_duplicates(subset=['tag']).copy()
    
    # Sort by 'jugador'
    df_tags_map = df_tags_map.sort_values(by='jugador').reset_index(drop=True)
    

    buffer = BytesIO()
    df_tags_map.to_excel(buffer, index=False, engine='xlsxwriter')
    buffer.seek(0)

    excel_path = f"{dropbox_path}/tags.xlsx"

    try:
        # Check if the file exists
        try:
            dbx.files_get_metadata(excel_path)
            print(f"File {excel_path} already exists. Deleting it.")
            dbx.files_delete_v2(excel_path)
        except dropbox.exceptions.ApiError as e:
            if isinstance(e.error, dropbox.files.GetMetadataError) and e.error.is_path() and e.error.get_path().is_not_found():
                print(f"File {excel_path} does not exist. Proceeding to create it.")
            else:
                raise  # Re-raise other exceptions

        # Upload the new file
        dbx.files_upload(buffer.read(), excel_path)
        print(f"Tags Excel file uploaded to {excel_path}")

    except dropbox.exceptions.ApiError as e:
        print(f"Error handling the Excel file: {e}")



def get_dropbox_folder_structure(dbx, path=""):
    """Recursively fetch Dropbox folder structure."""
    try:
        folder_structure = dbx.files_list_folder(path)
        return {entry.name: entry for entry in folder_structure.entries}
    except ApiError as e:
        print(f"Error fetching Dropbox folder structure: {e}")
        return {}

def select_dropbox_folder(dbx):
    """Show a folder selection dialog with the ability to explore and select subdirectories in Dropbox."""
    selected_folder = None  # Define the variable to store the selected folder

    def populate_tree(parent, path):
        """Populate the tree view with folder contents."""
        try:
            folder_structure = get_dropbox_folder_structure(dbx, path)
            for name, entry in folder_structure.items():
                if isinstance(entry, dropbox.files.FolderMetadata):
                    node_id = tree.insert(parent, 'end', text=name, values=(entry.path_lower,))
                    # Add a dummy child to allow expanding
                    tree.insert(node_id, 'end')
        except Exception as e:
            print(f"Error fetching folder contents: {e}")

    def on_open(event):
        """Handle expanding a folder to load its contents."""
        selected_item = tree.focus()
        folder_path = tree.item(selected_item, 'values')[0]

        # Check if the folder is already populated
        if tree.get_children(selected_item):
            # If there are already children, don't reload
            if len(tree.get_children(selected_item)) == 1:
                # If there's only a dummy child, populate the folder
                tree.delete(tree.get_children(selected_item)[0])
                populate_tree(selected_item, folder_path)

    def on_select():
        """Set the selected folder and close the dialog."""
        nonlocal selected_folder
        selected_item = tree.focus()
        selected_folder = tree.item(selected_item, 'values')[0]
        dialog.destroy()

    # Fetch root folder structure
    root_structure = get_dropbox_folder_structure(dbx, "")

    # Create Tkinter dialog
    dialog = Toplevel()
    dialog.title("Select Dropbox Folder")
    dialog.geometry("500x400")

    # Treeview for folder structure
    tree = ttk.Treeview(dialog)
    tree.heading('#0', text='Dropbox Folders', anchor='w')
    tree.column('#0', stretch=True)

    # Populate the root folders
    populate_tree('', '')

    # Bind expand event
    tree.bind('<<TreeviewOpen>>', on_open)

    # Scrollbar
    scrollbar = Scrollbar(dialog, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side="right", fill="y")

    tree.pack(fill="both", expand=True)

    # Select button
    Button(dialog, text="Select", command=on_select).pack(pady=5)

    dialog.wait_window()
    return selected_folder


def main():
    # Select local folder
    local_folder = select_folder("Select the folder containing images")
    if not local_folder:
        print("No folder selected. Exiting.")
        return
    
    # Instructions 

    # Get authenticated Dropbox client using OAuth
    dbx = get_dropbox_client()
    if not dbx:
        print("Dropbox authentication failed. Exiting.")
        return

    # Select Dropbox folder path
    dropbox_path = select_dropbox_folder(dbx)
    if not dropbox_path:
        print("No Dropbox path selected. Exiting.")
        return

    # Extract Finder tags
    tags_dict = get_finder_tags(local_folder)

    # Create Dropbox folder
    create_dropbox_folder(dbx, dropbox_path)

    # Upload files and add tags
    for file, tags in tags_dict.items():
        local_file_path = os.path.join(local_folder, file)
        remote_file_path = f"{dropbox_path}/{file}"
        upload_file(dbx, local_file_path, remote_file_path)
        add_tags_to_file(dbx, remote_file_path, tags)

    # Generate and upload Excel with tag mappings
    generate_and_upload_excel(dbx, tags_dict, dropbox_path)

if __name__ == "__main__":
    main()
