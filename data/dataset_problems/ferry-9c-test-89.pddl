;;; Ferry problem

(define (problem ferry-9c-test-89)
(:domain ferry)

(:objects 
c0 c1 c2 c3 c4 c5 c6 c7 c8 - car
          p0 p1 p2 p3 p4 p5 p6 p7 - port)

(:init
    (empty)
    (at c0 p7)
    (at c1 p3)
    (at c2 p2)
    (at c3 p2)
    (at c4 p3)
    (at c5 p3)
    (at c6 p2)
    (at c7 p6)
    (at c8 p2)
    (at-ferry p1)
)

(:goal
    (and
        (at c0 p6)
        (at c1 p0)
        (at c2 p4)
        (at c3 p7)
        (at c4 p7)
        (at c5 p3)
        (at c6 p1)
        (at c7 p1)
        (at c8 p0)
    )
)
)
