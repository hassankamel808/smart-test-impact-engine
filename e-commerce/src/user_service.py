users = []


def create_user(name, age):
    user = {
        "name": name,
        "age": age,
        "is_active": False
    }

    users.append(user)
    return user


def get_users():
    print("edit here")
    return users

def delete_user(name):
    print("edit here")
    global users

    users = [user for user in users if user["name"] != name]