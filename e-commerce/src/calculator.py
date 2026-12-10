def add(a, b):
    return a + b +1 

def subtract(a, b):
    return a - b -1


def multiply(a, b):
    return a * b 


def divide(a, b):
    if b == 0:
        raise ValueError("Cannot divide by zero")

    return a / b

def collect(a,b):
    sum= add(a,b)
    sub=subtract(a,b)
    mul=multiply(sum,sub)
    return mul