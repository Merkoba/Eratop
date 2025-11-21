
import git
import os

repo_path = "/home/yo/code/armtrak"
tag_name = "1101"
file_path = "sockets/ships.js"

try:
    repo = git.Repo(repo_path)
    print(f"Repo loaded: {repo.working_dir}")

    # Find tag
    tag = next((t for t in repo.tags if t.name == tag_name), None)
    if tag:
        print(f"Tag found: {tag.name}")
        commit = tag.commit
        print(f"Commit: {commit.hexsha}")

        try:
            blob = commit.tree[file_path]
            print(f"Blob found: {blob.path}")
            print(f"Content length: {len(blob.data_stream.read())}")
        except Exception as e:
            print(f"Error accessing file: {e}")
            import traceback
            traceback.print_exc()

            # Try with leading slash
            try:
                print("Trying with leading slash...")
                blob = commit.tree["/" + file_path]
                print(f"Blob found: {blob.path}")
            except Exception as e2:
                print(f"Error accessing file with slash: {e2}")

    else:
        print(f"Tag {tag_name} not found")
        # List some tags
        print("Available tags:", [t.name for t in repo.tags[:5]])

except Exception as e:
    print(f"Error: {e}")
