import drive


def main():
    service, session = drive.get_photos_service()
    drive.sync_local_images_to_google_photos(service, session, "images")


if __name__ == "__main__":
    main()
