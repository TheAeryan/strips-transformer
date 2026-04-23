;;; Ferry problem

(define (problem ferry-9c-plan-init-atoms-92)
(:domain ferry)

(:objects 
c0 c1 c2 c3 c4 c5 c6 c7 c8 - car
          p0 p1 p2 p3 p4 p5 p6 p7 - port)

(:init
    (empty)
    (at c0 p4)
    (at c1 p1)
    (at c2 p6)
    (at c3 p1)
    (at c4 p6)
    (at c5 p4)
    (at c6 p1)
    (at c7 p2)
    (at c8 p6)
    (at-ferry p7)
)

(:goal
    (and
        (at c0 p6)
        (at c1 p4)
        (at c2 p2)
        (at c3 p1)
        (at c4 p2)
        (at c5 p3)
        (at c6 p1)
        (at c7 p2)
        (at c8 p4)
    )
)
)
