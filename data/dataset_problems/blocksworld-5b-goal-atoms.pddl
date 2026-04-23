(define (problem goal_atoms_problem)

(:domain blocksworld)

(:objects
        b1 b2 b3 b4 b5 - block
)

(:init
        (on b1 b2)
        (on b1 b3)
        (on b1 b4)
        (on b1 b5)
        (on b2 b1)
        (on b2 b3)
        (on b2 b4)
        (on b2 b5)
        (on b3 b1)
        (on b3 b2)
        (on b3 b4)
        (on b3 b5)
        (on b4 b1)
        (on b4 b2)
        (on b4 b3)
        (on b4 b5)
        (on b5 b1)
        (on b5 b2)
        (on b5 b3)
        (on b5 b4)
)

(:goal (and
))
)